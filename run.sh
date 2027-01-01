#!/usr/bin/env bash
# Starts the moveset editor. Nothing needs to be installed: uv (the Python manager) is
# downloaded into .tools, and it downloads Python and the packages.
cd "$(dirname "$(readlink -f "$0")")" || exit 1

export UV_PYTHON_INSTALL_DIR="$PWD/.tools/python"
export UV_PYTHON_PREFERENCE=only-managed

MSE_UV="$PWD/.tools/uv"
if [ ! -x "$MSE_UV" ]; then
  MSE_UV=$(command -v uv)
fi
if [ -z "$MSE_UV" ]; then
  echo "Downloading uv..."
  curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$PWD/.tools" sh || exit 1
  MSE_UV="$PWD/.tools/uv"
fi
export MSE_UV

exec "$MSE_UV" run --no-project scripts/launch.py "$@"
