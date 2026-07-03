project('podcast-recorder', 'c',
  version: '0.1.0',
  meson_version: '>= 0.60.0',
)

run_target('run',
  command: ['python3', '-m', 'src'],
)

run_target('lint',
  command: ['python3', '-m', 'flake8', 'src/'],
)
