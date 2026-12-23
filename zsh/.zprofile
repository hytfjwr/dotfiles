eval "$(/opt/homebrew/bin/brew shellenv)"

# mise shims for login shells that never read .zshrc (`zsh -lc`, used by tools
# and agents). Without this they fall back to Homebrew's node and python.
# Interactive shells replace the shims with `mise activate zsh` in .zshrc.
# Keep it above the ~/.local/bin line so codex there still wins over its shim.
eval "$(mise activate zsh --shims)"

# Added by OrbStack: command-line tools and integration
# This won't be added again if you remove it.
source ~/.orbstack/shell/init.zsh 2>/dev/null || :

# >>> Codex installer >>>
export PATH="$HOME/.local/bin:$PATH"
# <<< Codex installer <<<
