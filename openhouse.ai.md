# OpenHouse Hermes WebUI

Hermes WebUI is the OpenHouse menu entry for Hermes. It should be opened in an embedded WebView at:

```text
http://127.0.0.1:23084
```

## Service Contract

- Service name: `hermes-webui`
- Service owner: service-manager
- Group tag: `group:local-stack`
- Component tag: `openhouse-component:hermes-webui`
- Health: `GET http://127.0.0.1:23084/health`
- Component registry: `/root/.config/openhouseai/components.d/hermes-webui.json`

## User Actions

- Open Hermes: open component `hermes-webui` in WebView.
- Start Hermes: start service-manager service `hermes-webui`.
- Stop Hermes: stop service-manager service `hermes-webui`.
- Restart Hermes: restart service-manager service `hermes-webui`.
- Diagnose Hermes: read service logs, then call `/health`.
- Configure third-party API: open Settings -> Providers, add an OpenAI-compatible API, fetch models, choose the default model, then save.
- Choose workspace: open Workspaces, create a workspace, and use the directory tree rooted at `/root` to select a project folder.

## Runtime Paths

- Hermes Agent: `/root/smallphoneai-repos/hermes/hermes-agent`
- Hermes WebUI: `/root/smallphoneai-repos/hermes/hermes-webui`
- Hermes data: `/root/.hermes`
- Default workspace root: `/root`

## AI Guidance

When a user asks to use Hermes, do not guess shell commands. First verify the `hermes-webui` component manifest exists, then use the WebView entry or service-manager service. If the service is not running, start `hermes-webui` through service-manager and verify `/health`.

Provider probes only allow `http` and `https`, block local/private/metadata-style targets by default, disable redirects, and use a short timeout. A local model gateway can be enabled only by setting `HERMES_WEBUI_ALLOW_PRIVATE_PROVIDER_PROBE=1` in the Hermes WebUI service environment.

The first-run APK bundle contains Hermes Agent and Hermes WebUI source snapshots. GitHub is only an optional update path; installing dependencies may still use package registries such as PyPI.
