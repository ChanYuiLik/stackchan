# Stack-chan + Hermes overlay

This workspace adds a **reversible Hermes voice layer** on top of the upstream [M5Stack StackChan](StackChan/) project.

| Path | Role |
|------|------|
| [StackChan/](StackChan/) | Upstream firmware, server, app (unchanged baseline) |
| [hermes-bridge/](hermes-bridge/) | Xiaozhi voice bridge + robot tools (expressions, head, LED) + Cantonese |
| [StackChan/firmware/overlays/hermes/](StackChan/firmware/overlays/hermes/) | Optional firmware overlay (OTA URL + `secret_logic`) |

## Rollback

1. Stop `stackchan-hermes-bridge`
2. Build firmware with `CONFIG_STACKCHAN_HERMES_OVERLAY=n`
3. Or restore factory firmware via M5Burner

See [hermes-bridge/README.md](hermes-bridge/README.md) and [StackChan/firmware/overlays/hermes/README.md](StackChan/firmware/overlays/hermes/README.md).
