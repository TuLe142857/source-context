# Generate Python files from `scip.proto`

The [`scip.proto`](scip.proto) file is sourced from the [scip-code/scip](https://github.com/scip-code/scip) repository at commit `e01e97efac2f6b8c266b4d04825f1f1eab7b8f6c`.

Run the following command to generate Python and type stub files:

```shell
cd backend/app/engine/scip/proto
uv run python -m grpc_tools.protoc -I=. --python_out=. --pyi_out=. scip.proto
```