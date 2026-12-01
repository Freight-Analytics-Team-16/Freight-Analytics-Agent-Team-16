#!/bin/zsh
# Double-click on this Mac. Keep the terminal open while presenting.
cd "${0:A:h:h}" || exit 1
if [[ ! -x .venv/bin/python ]]; then
  print 'Run uv sync in the repository first.'
  exit 1
fi
if [[ ! -x data/interim/local-preview/tools/cloudflared ]]; then
  print 'Install cloudflared as described in docs/deployment/temporary.md first.'
  exit 1
fi
.venv/bin/python deploy/temporary.py
print '\nTemporary sharing stopped. Press Enter to close.'
read
