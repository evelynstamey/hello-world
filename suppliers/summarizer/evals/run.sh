# Runs the eval in the l Supplier's container, against this checkout's AI Gateway, which holds
# the development AI key (docs/gateway.md). Its daily limit and records apply.
set -eu
if [ "$(cat secrets/ai_key)" = no-development-AI-key ]; then
  echo "secrets/ai_key holds no development AI key. See docs/gateway.md." >&2
  exit 1
fi
docker compose build gateway supplier-l
docker compose up --detach --wait gateway
docker compose run --rm --no-deps --volume "$PWD/suppliers/summarizer/evals:/evals:ro" \
  supplier-l python /evals/injection.py
