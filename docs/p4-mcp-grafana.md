# P4: connecting mcp-grafana (Checkpoint 0)

Grafana is anonymous-Admin on http://localhost:3000, so no token is needed locally.

Run on whichever machine has the stack (not needed on a no-Docker laptop):

    docker run --rm -i --network host -e GRAFANA_URL=http://localhost:3000 mcp/grafana -t stdio

MCP client config (Claude Desktop / Claude Code):

    { "mcpServers": { "grafana": {
        "command": "docker",
        "args": ["run","--rm","-i","--network","host","-e","GRAFANA_URL=http://localhost:3000","mcp/grafana","-t","stdio"] } } }

If you prefer the binary: `go install github.com/grafana/mcp-grafana/cmd/mcp-grafana@latest`, then
`GRAFANA_URL=http://localhost:3000 mcp-grafana`. (Verify flags against the repo README.)

Checkpoint 0 test: ask the client to list datasources (expect prometheus, tempo, loki, mysql), then run
`up` against prometheus.
