GO_CMD ?= go
BINARY_NAME ?= terminal-ai-go

.PHONY: build build-mac-amd64 build-mac-arm64 build-windows

build:
	$(GO_CMD) build -o bin/$(BINARY_NAME) ./cmd/terminal-ai-go

build-mac-amd64:
	GOOS=darwin GOARCH=amd64 $(GO_CMD) build -o bin/$(BINARY_NAME)-mac-amd64 ./cmd/terminal-ai-go

build-mac-arm64:
	GOOS=darwin GOARCH=arm64 $(GO_CMD) build -o bin/$(BINARY_NAME)-mac-arm64 ./cmd/terminal-ai-go

build-windows:
	GOOS=windows GOARCH=amd64 $(GO_CMD) build -o bin/$(BINARY_NAME)-windows-amd64.exe ./cmd/terminal-ai-go
