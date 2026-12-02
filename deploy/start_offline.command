#!/bin/zsh
# One terminal owns both the saved synthetic demo and its password-protected sharing process.
cd "${0:A:h:h}" || exit 1
if [[ ! -x .venv/bin/python ]]; then
  print 'Run uv sync in the repository first.'
  exit 1
fi
demo_db=data/interim/runs/demo-after-merge-20261202/run.sqlite
if [[ ! -f "$demo_db" ]]; then
  demo_db=data/interim/runs/demo-offline/run.sqlite
  if [[ ! -f "$demo_db" ]]; then
    .venv/bin/python scratch/demo/build_offline_demo.py || exit 1
  fi
fi
.venv/bin/python deploy/temporary.py --db "$demo_db" --backend-port 8767
print '\nOffline sharing stopped. Press Enter to close.'
read
