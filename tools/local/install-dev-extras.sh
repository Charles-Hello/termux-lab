#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get -y -o Dpkg::Options::=--force-confold install aidl
apt-get clean
mkdir -p "$HOME/.npm-global"
npm config set prefix "$HOME/.npm-global"
# The original 2.1.167 Claude package has no Android artifact; use the official JS CLI.
npm install -g --prefix "$HOME/.npm-global" @mmmbuto/codex-cli-termux@0.163.0-termux.3 @anthropic-ai/claude-code@2.1.63
python -m pip install --user requests==2.32.4 certifi==2025.8.3 charset-normalizer==3.4.3 idna==3.10 urllib3==2.5.0
printf '\nLAB_EXTRAS_COMPLETE\n'
