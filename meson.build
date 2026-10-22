project('cast-recorder', 'c',
  version: '0.1.0',
  meson_version: '>= 0.60.0',
)

# Prefer the project's venv interpreter when present; fall back to PATH.
fs = import('fs')
if fs.exists('venv/bin/python3')
  python = find_program('venv/bin/python3')
else
  python = find_program('python3')
endif

run_target('run',
  command: [python, '-m', 'src'],
)

run_target('check',
  command: [python, '-m', 'pytest', meson.current_source_dir() / 'tests'],
)

run_target('install-dev',
  command: [find_program('data/install-dev.sh')],
)

run_target('lint',
  command: [python, '-m', 'flake8', 'src/'],
)
