# Run by scripts/eval, from the repo's folder. It asks through this checkout's own AI Gateway,
# whose daily limit and records then cover the eval. It costs money and needs Docker.
set -eu
docker compose up --detach --wait --build gateway
docker compose run --rm --build --no-deps \
  --volume "$PWD/suppliers/hat/evals:/evals:ro" supplier-w python /evals/judge.py
