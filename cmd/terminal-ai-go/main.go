package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"os/exec"
	"strings"
	"time"

	"github.com/aws/aws-sdk-go-v2/aws"
	"github.com/aws/aws-sdk-go-v2/config"
	"github.com/aws/aws-sdk-go-v2/service/bedrockruntime"
)

type AppConfig struct {
	AWSRegion            string
	AWSProfile           string
	ModelID              string
	MaxTokens            int
	Temperature          float64
	Shell                string
	ConfirmBeforeExecute bool
}

func getenv(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func getenvBool(key string, def bool) bool {
	if v := os.Getenv(key); v != "" {
		vl := strings.ToLower(v)
		return vl == "1" || vl == "true" || vl == "yes" || vl == "y"
	}
	return def
}

func getenvInt(key string, def int) int {
	if v := os.Getenv(key); v != "" {
		var i int
		_, err := fmt.Sscanf(v, "%d", &i)
		if err == nil {
			return i
		}
	}
	return def
}

func getenvFloat(key string, def float64) float64 {
	if v := os.Getenv(key); v != "" {
		var f float64
		_, err := fmt.Sscanf(v, "%f", &f)
		if err == nil {
			return f
		}
	}
	return def
}

func loadConfig() AppConfig {
	return AppConfig{
		AWSRegion:            getenv("AWS_REGION", "us-east-1"),
		AWSProfile:           os.Getenv("AWS_PROFILE"),
		ModelID:              getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-sonnet-20240229-v1:0"),
		MaxTokens:            getenvInt("BEDROCK_MAX_TOKENS", 1024),
		Temperature:          getenvFloat("BEDROCK_TEMPERATURE", 0.1),
		Shell:                getenv("TERMINAL_AI_SHELL", "/bin/zsh"),
		ConfirmBeforeExecute: getenvBool("TERMINAL_AI_CONFIRM_BEFORE_EXECUTE", true),
	}
}

func main() {
	execute := flag.Bool("execute", false, "Execute the generated command")
	yes := flag.Bool("yes", false, "Skip confirmation prompt when executing")
	provider := flag.String("provider", "bedrock", "AI provider to use (only 'bedrock' supported in Go version)")
	verbose := flag.Bool("verbose", getenvBool("TERMINAL_AI_VERBOSE", false), "Enable verbose output")
	dryRun := flag.Bool("dry-run", false, "Show what would be done without executing")

	flag.Parse()
	instruction := strings.TrimSpace(strings.Join(flag.Args(), " "))

	if instruction == "" {
		fmt.Fprintf(os.Stderr, "Usage: %s [options] \"instruction...\"\n", os.Args[0])
		flag.PrintDefaults()
		os.Exit(1)
	}

	if *provider != "bedrock" {
		fmt.Fprintln(os.Stderr, "Only 'bedrock' provider is supported in the Go implementation")
		os.Exit(1)
	}

	cfg := loadConfig()

	if *verbose {
		fmt.Fprintf(os.Stderr, "Using provider: %s\n", *provider)
		fmt.Fprintf(os.Stderr, "AWS region: %s\n", cfg.AWSRegion)
		fmt.Fprintf(os.Stderr, "Model ID: %s\n", cfg.ModelID)
	}

	ctx, cancel := context.WithTimeout(context.Background(), 60*time.Second)
	defer cancel()

	command, err := generateCommandWithBedrock(ctx, cfg, instruction)
	if err != nil {
		fmt.Fprintf(os.Stderr, "Error generating command: %v\n", err)
		os.Exit(1)
	}

	fmt.Println()
	fmt.Println("Generated Command:")
	fmt.Printf("  %s\n\n", command)

	if *dryRun {
		fmt.Fprintln(os.Stderr, "[dry-run] Command not executed")
		return
	}

	if *execute {
		shouldExecute := *yes || !cfg.ConfirmBeforeExecute
		if !shouldExecute {
			fmt.Print("Execute this command? [y/N]: ")
			var resp string
			if _, err := fmt.Scanln(&resp); err == nil {
				resp = strings.ToLower(strings.TrimSpace(resp))
				shouldExecute = resp == "y" || resp == "yes"
			}
		}

		if shouldExecute {
			if *verbose {
				fmt.Fprintln(os.Stderr, "Executing...")
			}
			shell := cfg.Shell
			if shell == "" {
				shell = "/bin/zsh"
			}
			cmd := exec.Command(shell, "-c", command)
			cmd.Stdout = os.Stdout
			cmd.Stderr = os.Stderr
			cmd.Stdin = os.Stdin
			if err := cmd.Run(); err != nil {
				fmt.Fprintf(os.Stderr, "Command execution error: %v\n", err)
			}
		} else {
			fmt.Fprintln(os.Stderr, "Command not executed")
		}
	}
}

func generateCommandWithBedrock(ctx context.Context, cfg AppConfig, instruction string) (string, error) {
	awsCfgOpts := []func(*config.LoadOptions) error{
		config.WithRegion(cfg.AWSRegion),
	}

	if cfg.AWSProfile != "" {
		awsCfgOpts = append(awsCfgOpts, config.WithSharedConfigProfile(cfg.AWSProfile))
	}

	awsCfg, err := config.LoadDefaultConfig(ctx, awsCfgOpts...)
	if err != nil {
		return "", fmt.Errorf("loading AWS config: %w", err)
	}

	client := bedrockruntime.NewFromConfig(awsCfg)

	prompt := buildPrompt(instruction)

	body := map[string]any{
		"anthropic_version": "bedrock-2023-05-31",
		"max_tokens":        cfg.MaxTokens,
		"temperature":       cfg.Temperature,
		"system":            systemPrompt(),
		"messages": []map[string]any{
			{"role": "user", "content": prompt},
		},
	}

	payload, err := json.Marshal(body)
	if err != nil {
		return "", fmt.Errorf("marshalling request body: %w", err)
	}

	out, err := client.InvokeModel(ctx, &bedrockruntime.InvokeModelInput{
		ModelId:     aws.String(cfg.ModelID),
		Body:        payload,
		ContentType: aws.String("application/json"),
		Accept:      aws.String("application/json"),
	})
	if err != nil {
		return "", fmt.Errorf("calling Bedrock: %w", err)
	}

	respBytes := out.Body

	var resp struct {
		Content []struct {
			Text string `json:"text"`
		} `json:"content"`
	}
	if err := json.Unmarshal(respBytes, &resp); err != nil {
		return "", fmt.Errorf("unmarshalling response: %w", err)
	}
	if len(resp.Content) == 0 {
		return "", fmt.Errorf("empty response from model")
	}

	cmd := strings.TrimSpace(resp.Content[0].Text)
	return cmd, nil
}

func buildPrompt(instruction string) string {
	var b strings.Builder
	b.WriteString("You are an AI assistant that converts natural language into safe, concise shell commands.\\n")
	b.WriteString("Return only the command to run, without explanation or formatting.\\n\\n")
	b.WriteString("Instruction: ")
	b.WriteString(instruction)
	b.WriteString("\\nCommand:")
	return b.String()
}

func systemPrompt() string {
	return "You are Terminal AI, an assistant that turns natural language instructions into practical shell commands. Focus on safety, avoid destructive actions unless explicitly requested, and return a single command string."
}
