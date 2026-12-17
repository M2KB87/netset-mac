#!/bin/zsh
cd "$(dirname "$0")" && python3 netset.py
echo; read -s -k 1 "?Press any key to close."
