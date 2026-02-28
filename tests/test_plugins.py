"""Tests for plugins."""

import pytest

from terminal_ai.plugins.base import BasePlugin, PluginManager
from terminal_ai.plugins.examples import SafetyPlugin, VerbosePlugin


class TestBasePlugin:
    """Tests for BasePlugin class."""

    def test_default_pre_process_returns_input(self):
        """Test that default pre_process returns input unchanged."""

        class TestPlugin(BasePlugin):
            name = "test"

        plugin = TestPlugin()
        assert plugin.pre_process("test instruction") == "test instruction"

    def test_default_post_process_returns_input(self):
        """Test that default post_process returns input unchanged."""

        class TestPlugin(BasePlugin):
            name = "test"

        plugin = TestPlugin()
        assert plugin.post_process("ls -la") == "ls -la"

    def test_enable_disable(self):
        """Test plugin enable/disable functionality."""

        class TestPlugin(BasePlugin):
            name = "test"

        plugin = TestPlugin()
        assert plugin.enabled

        plugin.disable()
        assert not plugin.enabled

        plugin.enable()
        assert plugin.enabled


class TestSafetyPlugin:
    """Tests for SafetyPlugin."""

    def test_wraps_dangerous_rm_command(self):
        """Test that dangerous rm commands are wrapped."""
        plugin = SafetyPlugin()
        command = "rm -rf /important"
        result = plugin.post_process(command)

        assert "⚠️" in result
        assert "confirm" in result.lower()

    def test_allows_safe_commands(self):
        """Test that safe commands pass through unchanged."""
        plugin = SafetyPlugin()
        safe_command = "ls -la"
        assert plugin.post_process(safe_command) == safe_command


class TestVerbosePlugin:
    """Tests for VerbosePlugin."""

    def test_adds_verbose_flag_to_cp(self):
        """Test that verbose flag is added to cp."""
        plugin = VerbosePlugin()
        plugin.enable()

        result = plugin.post_process("cp file1 file2")
        assert "-v" in result

    def test_does_not_duplicate_verbose_flag(self):
        """Test that verbose flag isn't duplicated."""
        plugin = VerbosePlugin()
        plugin.enable()

        result = plugin.post_process("cp -v file1 file2")
        assert result.count("-v") == 1


class TestPluginManager:
    """Tests for PluginManager."""

    def test_register_and_get_plugin(self):
        """Test registering and retrieving a plugin."""
        manager = PluginManager()

        class TestPlugin(BasePlugin):
            name = "test"

        plugin = TestPlugin()
        manager.register(plugin)

        assert manager.get("test") is plugin

    def test_unregister_plugin(self):
        """Test unregistering a plugin."""
        manager = PluginManager()

        class TestPlugin(BasePlugin):
            name = "test"

        manager.register(TestPlugin())
        manager.unregister("test")

        assert manager.get("test") is None

    def test_run_pre_process_chain(self):
        """Test running pre-process through multiple plugins."""
        manager = PluginManager()

        class Plugin1(BasePlugin):
            name = "p1"

            def pre_process(self, instruction):
                return f"[P1]{instruction}"

        class Plugin2(BasePlugin):
            name = "p2"

            def pre_process(self, instruction):
                return f"[P2]{instruction}"

        manager.register(Plugin1())
        manager.register(Plugin2())

        result = manager.run_pre_process("test")
        assert "[P1]" in result
        assert "[P2]" in result

    def test_skips_disabled_plugins(self):
        """Test that disabled plugins are skipped."""
        manager = PluginManager()

        class TestPlugin(BasePlugin):
            name = "test"

            def pre_process(self, instruction):
                return f"[PROCESSED]{instruction}"

        plugin = TestPlugin()
        plugin.disable()
        manager.register(plugin)

        result = manager.run_pre_process("test")
        assert "[PROCESSED]" not in result
