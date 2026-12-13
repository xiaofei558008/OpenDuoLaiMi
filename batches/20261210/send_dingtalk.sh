#!/bin/bash
set -euo pipefail
MD=${1:?}
TITLE=${2:-"OpenDoremi AutoDL 流水线"}
KEY=/home/box/.ssh/aliyun_xiaofei
HOST=xiaofei@8.133.18.102
scp -i "$KEY" -o StrictHostKeyChecking=no "$MD" "$HOST:~/dd.md"
ssh -i "$KEY" -o StrictHostKeyChecking=no "$HOST" 'cd ~/pyscript; PY=python3; $PY -c "import requests" 2>/dev/null || PY=~/miniforge3/bin/python; $PY api/dingtalk_robot_with_token.py --markdown --title "'"$TITLE"'" --content "$(cat ~/dd.md)" 2>&1 | tail -20'
