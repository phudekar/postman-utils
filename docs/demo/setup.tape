# Shared hidden setup (sourced by the other tapes): starts the fake Postman API and seeds a backup folder.
Hide
Type "export PS1='$ ' PATH=$PWD/.venv/bin:$PATH POSTMAN_API_KEY=demo-key POSTMAN_API_BASE_URL=http://127.0.0.1:5555 POSTMAN_BACKUP_DIR=/tmp/postman-utils-demo" Enter
Type "python docs/demo/fake_postman.py --seed /tmp/postman-utils-demo >/dev/null 2>&1 & sleep 1; clear" Enter
Sleep 1.5s
Show
