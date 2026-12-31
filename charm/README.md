# Run hub-api on Kubernetes with Juju (Linux and macOS)

These steps run [hub-api](https://github.com/edgarrmondragon/hub-api/) on a local MicroK8s cluster, using the repository's existing Dockerfile and a small custom charm. Both amd64 and arm64 (including Apple Silicon) are covered.

> **Status:** untested. The charm and commands have not been built or deployed.

## 0. Get an Ubuntu environment

**Ubuntu Linux:** use your machine directly and go to step 1. These steps assume 26.04 LTS.

**macOS (or another Linux distribution with Multipass):** create a VM. On macOS, install Multipass with Homebrew:

```bash
brew install --cask multipass
```

Then:

```bash
multipass launch 26.04 --name juju --cpus 4 --memory 8G --disk 50G
multipass shell juju
```

Run all of the following steps **inside the VM** unless noted. Clone the repository there rather than mounting a folder from your computer, to avoid permission problems.

## 1. Install the tools

You need `sudo`, Git and internet access.

```bash
sudo snap install microk8s --channel 1.37-strict/stable
sudo snap install juju --channel 4.1/stable
sudo snap install charmcraft --classic --channel 4.x/stable
sudo snap install astral-uv --classic       # locks the charm's dependencies
sudo snap install lxd --channel 6/stable    # Charmcraft builds inside LXD
command -v docker || sudo snap install docker
sudo adduser $USER snap_microk8s
sudo adduser $USER lxd
```

Log out and back in so the new groups apply (in Multipass: `exit`, then `multipass shell juju`). Then:

```bash
sudo lxd init --auto
sudo microk8s enable hostpath-storage
sudo microk8s enable registry
sudo microk8s status --wait-ready

mkdir -p ~/.local/share
juju bootstrap microk8s dev-controller --bootstrap-constraints arch=$(dpkg --print-architecture)
```

Juju assumes `amd64` unless told otherwise. Without the `arch` constraint, bootstrap hangs on arm64 because the controller pod can't be scheduled.

## 2. Build and push the app image

```bash
git clone https://github.com/edgarrmondragon/hub-api
cd hub-api
sudo docker build -t localhost:32000/hub-api:v1 .
sudo docker push localhost:32000/hub-api:v1
```

The build downloads the Meltano Hub data and bakes it into `plugins.db`.

## 3. Create the charm

From the repository root:

```bash
mkdir -p charm/src
cd charm
```

`charmcraft.yaml`:

```yaml
type: charm
name: hub-api
title: Hub API
summary: Alternative Meltano Hub API.
description: Runs the hub-api container image.

base: ubuntu@26.04
platforms:
  amd64:
  arm64:

parts:
  charm:
    plugin: uv
    source: .
    build-snaps:
      - astral-uv

containers:
  api:
    resource: api-image

resources:
  api-image:
    type: oci-image
    description: Image built from the hub-api Dockerfile.
```

`pyproject.toml`:

```toml
[project]
name = "hub-api-charm"
version = "0.0.1"
requires-python = ">=3.14"
dependencies = [
    "ops>=3,<4",
]
```

`src/charm.py`:

```python
#!/usr/bin/env python3
"""Charm for hub-api."""

import ops

PORT = 8000


class HubApiCharm(ops.CharmBase):
    def __init__(self, framework: ops.Framework):
        super().__init__(framework)
        framework.observe(self.on["api"].pebble_ready, self._start)

    def _start(self, event: ops.PebbleReadyEvent):
        event.workload.add_layer(
            "api",
            {
                "services": {
                    "api": {
                        "override": "replace",
                        "command": "/app/bin/hub-api",
                        "startup": "enabled",
                        "environment": {
                            "DB_PATH": "/app/plugins.db",
                            "HUB_API_HOST": "0.0.0.0",
                            "HUB_API_PORT": str(PORT),
                            "HUB_API_INTERFACE": "asgi",
                            "HUB_API_LOG_ACCESS_ENABLED": "1",
                        },
                    }
                }
            },
            combine=True,
        )
        event.workload.replan()
        self.unit.set_ports(PORT)
        self.unit.status = ops.ActiveStatus()


if __name__ == "__main__":
    ops.main(HubApiCharm)
```

## 4. Pack and deploy

Still in `charm/`. `charmcraft pack` needs the `uv.lock` file that `uv lock` creates:

```bash
uv lock
charmcraft pack
juju add-model hub-api
juju deploy ./hub-api_$(dpkg --print-architecture).charm --resource api-image=localhost:32000/hub-api:v1 --constraints arch=$(dpkg --print-architecture)
watch --color -n 2 juju status --color
```

Wait until the unit shows `active`, then press Ctrl+C.

## 5. Check that it works

In one terminal:

```bash
sudo microk8s kubectl port-forward --address 0.0.0.0 -n hub-api pod/hub-api-0 8000:8000
```

`--address 0.0.0.0` makes the port reachable from other machines on the network. On a Linux host without a VM, leave it out.

Find the address to use:

- **Without a VM:** `localhost`
- **With Multipass:** run `multipass info juju` on your computer and use the VM's IPv4 address

Then, from your computer:

```bash
curl -I -X GET http://<address>:8000/meltano/api/v1/plugins/index
```

Expect `200 OK` with `server: granian`. To point Meltano (v4+) at it:

```bash
meltano config set meltano hub_api_root "http://<address>:8000/meltano/api/v1"
```

## Update the app or plugin data

Use a new tag each time. `--no-cache` forces the plugin data to be downloaded again.

```bash
# from the repository root
sudo docker build --no-cache -t localhost:32000/hub-api:v2 .
sudo docker push localhost:32000/hub-api:v2
juju attach-resource hub-api api-image=localhost:32000/hub-api:v2
```

## Troubleshooting

If `charmcraft pack` can't reach the internet, Docker's firewall rules may be blocking LXD:

```bash
sudo iptables -P FORWARD ACCEPT
```

For problems with the deployment:

```bash
juju debug-log --include hub-api/0 --replay
sudo microk8s kubectl logs -n hub-api hub-api-0 -c api
sudo microk8s kubectl exec -n hub-api hub-api-0 -c api -- /charm/bin/pebble services
```

## Remove

```bash
juju destroy-model hub-api
```

If you used Multipass, you can delete the VM from your computer:

```bash
multipass delete --purge juju
```

## Not covered

This setup is for local development. It has no ingress, TLS or health checks. For external access, add the ingress library to the charm and integrate it with `traefik-k8s`.
