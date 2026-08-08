#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${SCRIPT_DIR}/venv"
PYTHON_BIN="${VENV_DIR}/bin/python3"
MAIN_SCRIPT="${SCRIPT_DIR}/main.py"

log_info() {
    echo -e "\033[34m[INFO]\033[0m $1"
}

log_error() {
    echo -e "\033[31m[ERROR]\033[0m $1" >&2
}

if [[ ! -x "${PYTHON_BIN}" ]]; then
    log_error "仮想環境のPython実行ファイルが見つかりません: ${PYTHON_BIN}"
    log_error "事前に 'bash install.sh' を実行してください。"
    exit 1
fi

if [[ ! -f "${MAIN_SCRIPT}" ]]; then
    log_error "Pythonスクリプトが見つかりません: ${MAIN_SCRIPT}"
    exit 1
fi

log_info "DoorSound を起動します..."
exec "${PYTHON_BIN}" "${MAIN_SCRIPT}"
