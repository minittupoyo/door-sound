#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CURRENT_USER="$(whoami)"
SOUNDS_MOUNT_DIR="/mnt/sounds"
SAMBA_CONF="/etc/samba/smb.conf"

log_info() {
    echo -e "\033[34m[INFO]\033[0m $1"
}

log_warn() {
    echo -e "\033[33m[WARN]\033[0m $1"
}

log_error() {
    echo -e "\033[31m[ERROR]\033[0m $1" >&2
}

if [[ "${EUID}" -eq 0 ]]; then
    log_error "このスクリプトは root 権限で直接実行しないでください。"
    log_error "サービスを所有する一般ユーザーで実行してください。"
    exit 1
fi

log_info "=== DoorSound インストール開始 ==="
log_info "対象ディレクトリ: ${SCRIPT_DIR}"
log_info "実行ユーザー: ${CURRENT_USER}"

log_info "パッケージの更新と依存関係のインストール..."
sudo apt-get update
sudo apt-get install -y python3-dev python3-venv samba

log_info "音源用ディレクトリのセットアップ..."
sudo mkdir -p "${SOUNDS_MOUNT_DIR}"
sudo chown "${CURRENT_USER}:${CURRENT_USER}" "${SOUNDS_MOUNT_DIR}"

if [[ ! -L "${SCRIPT_DIR}/sounds" && ! -d "${SCRIPT_DIR}/sounds" ]]; then
    ln -sf "${SOUNDS_MOUNT_DIR}" "${SCRIPT_DIR}/sounds"
fi

log_info "Sambaの設定..."
if grep -q "\[door-sound\]" "${SAMBA_CONF}"; then
    log_warn "Samba設定に [door-sound] は既に存在します。スキップします。"
else
    sudo tee -a "${SAMBA_CONF}" > /dev/null << EOF

[door-sound]
path = ${SOUNDS_MOUNT_DIR}
available = yes
valid users = ${CURRENT_USER}
read only = no
browsable = yes
public = yes
writable = yes
EOF
fi

log_info "Samba ユーザーパスワードの設定 (${CURRENT_USER}):"
sudo smbpasswd -a "${CURRENT_USER}" || log_warn "Sambaパスワード設定がスキップされました。"
sudo systemctl restart smbd

log_info "Python仮想環境の構築..."
VENV_DIR="${SCRIPT_DIR}/venv"
if [[ ! -d "${VENV_DIR}" ]]; then
    python3 -m venv "${VENV_DIR}"
fi

"${VENV_DIR}/bin/pip" install --upgrade pip
if [[ -f "${SCRIPT_DIR}/requirements.txt" ]]; then
    "${VENV_DIR}/bin/pip" install -r "${SCRIPT_DIR}/requirements.txt"
fi

log_info "systemd ユーザーサービスの設定..."
USER_SYSTEMD_DIR="${HOME}/.config/systemd/user"
mkdir -p "${USER_SYSTEMD_DIR}"

SERVICE_FILE="${SCRIPT_DIR}/doorsound.service"
if [[ ! -f "${SERVICE_FILE}" ]]; then
    log_error "エラー: ${SERVICE_FILE} が見つかりません。"
    exit 1
fi

cp "${SERVICE_FILE}" "${USER_SYSTEMD_DIR}/"
systemctl --user daemon-reload
systemctl --user enable doorsound.service
systemctl --user restart doorsound.service

log_info "Lingering の有効化..."
sudo loginctl enable-linger "${CURRENT_USER}" || log_warn "Lingering の有効化に失敗しました。"

log_info "=== インストールが正常に完了しました！ ==="