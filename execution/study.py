"""Run the frozen execution study in stages.

  python study.py prepare dev       download and replay October 5-9 (about 2.3 GB)
  python study.py develop           fit, select, write reports/development.json
  python study.py freeze            lock code, protocol, data digests and models
  python study.py prepare holdout   download and replay October 10-11 (about 0.4 GB)
  python study.py holdout           open the locked days, once
