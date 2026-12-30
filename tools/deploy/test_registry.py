"""Hermetic publisher and transactional updater checks. No live account required."""
from contextlib import contextmanager
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

import hub_vps as deploy
import images
import updater_tag


REPO = "developer/cochelper"
DIGEST = REPO + "@sha256:" + "a" * 64
SHA = "c" * 40
TARGET = {"image": DIGEST, "revision": SHA, "overlay": "new\n"}


def metadata(role="app"):
    labels = {"io.cochelper.component": role, "io.cochelper.build": "190032022",
              "org.opencontainers.image.revision": SHA, "io.cochelper.archive": deploy.ARCHIVE}
    return {"Os": "linux", "Architecture": "amd64", "Config": {"Labels": labels},
            "RepoDigests": [DIGEST]}


@contextmanager
def installation():
    cwd = Path.cwd()
    with TemporaryDirectory() as temp:
        os.chdir(temp)
        try:
            yield
        finally:
            os.chdir(cwd)


class StandaloneUpdates(unittest.TestCase):
    def setUp(self):
        self.enterContext(installation())
        self.enterContext(patch.multiple(deploy, PROJECT=deploy.PROJECT, HUB_MODE=False,
                                         BASE=deploy.BASE, OVERLAY=deploy.OVERLAY))
        self.enterContext(patch.dict(os.environ))
        deploy.select_hub_project("compose.hub.yaml", "cochelper-local")
        deploy.BASE.write_bytes((images.ROOT / deploy.BASE).read_bytes())
        self.old = deploy.HUB_REPO + "@sha256:" + "a" * 64
        self.latest = {"image": deploy.HUB_REPO + "@sha256:" + "b" * 64, "revision": "d" * 40}
        self.labels = {
            "com.docker.compose.project.working_dir": str(Path.cwd()),
            "com.docker.compose.project": deploy.PROJECT,
            "com.docker.compose.service": "viewer",
            "com.docker.compose.project.config_files": str(deploy.BASE.absolute()),
        }
        self.viewer = {
            "Image": "image-id",
            "Config": {"Labels": self.labels, "Image": deploy.HUB_REPO + ":" + deploy.APP,
                       "Env": ["COCHELPER_LIVE_SLOTS=3"]},
            "HostConfig": {"PortBindings": {"8795/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8795"}]}},
            "Mounts": [
                {"Name": deploy.PROJECT + "_runtime", "Destination": "/data/local/tmp", "RW": False},
                {"Name": deploy.PROJECT + "_armies", "RW": True,
                 "Destination": "/app/extracts/derived/village-viewer/compositions-190032022"},
            ],
        }
        self.image = dict(metadata(), RepoDigests=[self.old])
        self.compose = self.enterContext(patch.object(deploy, "compose", return_value="viewer-id"))
        self.enterContext(patch.object(deploy, "run", side_effect=self.inspect))
        self.health = self.enterContext(patch.object(deploy, "health", return_value={"liveBusy": False, "revision": SHA}))
        self.pull = self.enterContext(patch.object(deploy, "pull", return_value=self.latest))
        self.keep = self.enterContext(patch.object(deploy, "keep_local"))
        self.enterContext(patch.object(deploy, "confirm"))
        self.enterContext(patch("builtins.print"))

    def inspect(self, *args):
        if args == ("docker", "inspect", "viewer-id"):
            return json.dumps([self.viewer])
        if args == ("docker", "image", "inspect", "image-id"):
            return json.dumps([self.image])
        self.fail(f"Unexpected command {args}")

    def test_upgrade_pins_both_versions_and_keeps_mounts_and_capacity(self):
        deploy.transaction("migrate")
        self.keep.assert_any_call(self.old)
        self.pull.assert_called_once_with(deploy.HUB_REPO, "app")
        state = json.loads(deploy.STATE.read_text())
        self.assertEqual(state["previous"]["image"], self.old)
        self.assertEqual(state["runtime_source"], deploy.INSTALLED)
        self.assertEqual(state["hub_slots"], "3")
        self.assertEqual(os.environ["COCHELPER_LIVE_SLOTS"], "3")
        self.assertEqual(state["current"]["image"], self.latest["image"])
        override = deploy.OVERLAY.read_text()
        self.assertIn(self.latest["image"], override)
        self.assertNotIn("prepare:", override)
        self.assertNotIn("volumes:", override)
        self.compose.assert_any_call("up", "-d", "--no-deps", "--no-build", "--pull", "never", "--wait",
                                     "--wait-timeout", "220", "viewer", overlay=True)
        self.labels["com.docker.compose.project.config_files"] += "," + str(deploy.OVERLAY.absolute())
        self.viewer["Config"]["Image"] = self.latest["image"]
        self.health.return_value = {"liveBusy": False, "revision": self.latest["revision"]}
        deploy.transaction("rollback")
        self.assertIn(self.old, deploy.OVERLAY.read_text())
        self.assertEqual(json.loads(deploy.STATE.read_text())["blocked"], self.latest["image"])

    def test_no_op_migration_seeds_state_for_the_watcher_without_rebuilding(self):
        self.pull.return_value = {"image": self.old, "revision": SHA}
        deploy.transaction("migrate")
        deploy.transaction("update")
        self.assertTrue(deploy.STATE.exists())
        self.assertTrue(deploy.OVERLAY.exists())
        self.assertFalse(any(item.args[0] == "up" for item in self.compose.call_args_list))

    def test_custom_or_busy_site_is_preserved(self):
        for mapping, key, replacement in [
            (self.viewer["Config"], "Image", deploy.HUB_REPO + ":app-v1.0.0"),
            (self.viewer["Config"], "Env", ["COCHELPER_LIVE_SLOTS=9"]),
            (self.viewer["Mounts"][0], "RW", True),
            (self.viewer["HostConfig"], "PortBindings", {}),
            (self.labels, "com.docker.compose.project.working_dir", "/other"),
            (self.labels, "com.docker.compose.project.config_files", "compose.dev.yaml"),
            (self.health.return_value, "liveBusy", True),
            (self.health.return_value, "revision", "wrong"),
        ]:
            with self.subTest(key=key), patch.dict(mapping, {key: replacement}), self.assertRaises(ValueError):
                deploy.transaction("migrate")
        self.pull.assert_not_called()
        self.keep.assert_not_called()
        self.assertFalse(deploy.STATE.exists())
        self.assertFalse(deploy.OVERLAY.exists())

    def test_busy_session_defers_interrupted_recovery(self):
        deploy.transaction("migrate")
        state = json.loads(deploy.STATE.read_text())
        state["pending"] = state["previous"]
        deploy.save(state)
        self.health.return_value["liveBusy"] = True
        with patch.object(deploy, "recover") as recover:
            deploy.transaction("update")
            recover.assert_not_called()
            self.health.side_effect = OSError("viewer unavailable")
            deploy.transaction("update")
            recover.assert_called_once()


class DockerUpdater(unittest.TestCase):
    def setUp(self):
        self.enterContext(installation())
        self.enterContext(patch.multiple(deploy, PROJECT="cochelper", HUB_MODE=False,
                                         BASE=Path("compose.yaml"), OVERLAY=Path("compose.override.yaml")))
        self.enterContext(patch.dict(os.environ, clear=True))
        self.enterContext(patch.object(sys, "argv", ["hub_vps.py", "--docker", "watch"]))
        self.enterContext(patch("builtins.print"))
        self.hub = Path("site.yaml")
        self.hub.write_bytes((images.ROOT / "compose.hub.yaml").read_bytes())
        self.labels = {
            "com.docker.compose.project.working_dir": str(Path.cwd()),
            "com.docker.compose.project": "my-village",
            "com.docker.compose.project.config_files": str(self.hub.absolute()),
        }
        self.viewers = "viewer-id"
        self.enterContext(patch.object(deploy, "run", side_effect=self.inspect))

    def inspect(self, *args):
        if args[:3] == ("docker", "ps", "-a"):
            self.assertIn("label=com.docker.compose.service=viewer", args)
            self.assertIn("label=com.docker.compose.project.working_dir=" + str(Path.cwd()), args)
            return self.viewers
        if args[:2] == ("docker", "inspect") and args[-1] == "viewer-id":
            return json.dumps(self.labels)
        self.fail(f"Unexpected command {args}")

    def test_automatic_first_adoption_then_periodic_update(self):
        def simulate(action, repo, source):
            if action == "migrate":
                deploy.STATE.write_text("{}")

        os.environ.update(DOCKER_HOST="tcp://wrong", COCHELPER_APP_TAG="custom", COMPOSE_PROJECT_NAME="wrong")
        with patch.object(deploy, "transaction", side_effect=simulate) as transaction, \
                patch.object(deploy.time, "sleep", side_effect=[None, StopIteration]) as sleep, \
                self.assertRaises(StopIteration):
            deploy.main()
        self.assertEqual(transaction.call_args_list, [call("migrate", deploy.HUB_REPO, deploy.INSTALLED),
                                                       call("update", deploy.HUB_REPO, None)])
        self.assertEqual(sleep.call_args_list, [call(600), call(600)])
        self.assertTrue(deploy.HUB_MODE)
        self.assertEqual((deploy.PROJECT, deploy.BASE), ("my-village", self.hub))
        self.assertNotIn("DOCKER_HOST", os.environ)
        self.assertNotIn("COCHELPER_APP_TAG", os.environ)
        self.assertNotIn("COMPOSE_PROJECT_NAME", os.environ)

    def test_initially_busy_or_unreachable_is_retried(self):
        os.environ["COCHELPER_UPDATE_INTERVAL"] = "90"
        with patch.object(deploy, "transaction", side_effect=[ValueError("busy"), OSError("offline"), None]) as op, \
                patch.object(deploy.time, "sleep", side_effect=[None, None, StopIteration]) as sleep, \
                self.assertRaises(StopIteration):
            deploy.main()
        self.assertEqual(op.call_args_list, [call("migrate", deploy.HUB_REPO, deploy.INSTALLED)] * 3)
        self.assertEqual(sleep.call_args_list, [call(90)] * 3)

    def test_existing_offline_installation_does_not_reenter_migration(self):
        deploy.BASE.write_bytes((images.ROOT / deploy.BASE).read_bytes())
        self.labels["com.docker.compose.project"] = "cochelper"
        self.labels["com.docker.compose.project.config_files"] = f"{deploy.BASE.absolute()},{deploy.OVERLAY.absolute()}"
        deploy.STATE.write_text("{}")
        with patch.object(deploy, "transaction") as op, patch.object(sys, "argv", ["cli", "--docker", "update"]):
            deploy.main()
        op.assert_called_once_with("update", deploy.HUB_REPO, None)
        self.assertFalse(deploy.HUB_MODE)

    def test_never_adopt_for_status_or_rollback(self):
        for action in ("status", "retry", "rollback"):
            with self.subTest(action=action), patch.object(deploy, "transaction") as op, \
                    patch.object(sys, "argv", ["cli", "--docker", action]):
                deploy.main()
            op.assert_called_once_with(action, deploy.HUB_REPO, None)
            self.assertFalse(deploy.STATE.exists())

    def test_ambiguous_directory_custom_files_and_wrong_projects_are_left_alone(self):
        for self.viewers in ("", "one\ntwo"):
            with self.assertRaises(ValueError):
                deploy.select_docker_project()
        self.viewers = "viewer-id"
        for path in ("/other/site.yaml", str(Path.cwd() / "custom.yaml"),
                     f"{self.hub.absolute()},{Path.cwd() / 'compose.dev.yaml'}"):
            with patch.dict(self.labels, {"com.docker.compose.project.config_files": path}), \
                    self.assertRaises(ValueError):
                deploy.select_docker_project()
        Path(".env").touch()
        with self.assertRaisesRegex(ValueError, "without .env"):
            deploy.select_docker_project()
        self.assertFalse(deploy.STATE.exists())

    def test_missing_viewer_recovery_requires_a_pending_switch(self):
        self.viewers = ""
        state = {"hub_project": "my-village", "hub_file": str(self.hub)}
        deploy.save(state)
        with self.assertRaisesRegex(ValueError, "original viewer"):
            deploy.select_docker_project()
        deploy.save(dict(state, pending=TARGET))
        deploy.select_docker_project()
        self.assertEqual((deploy.PROJECT, deploy.BASE), ("my-village", self.hub))

    def test_stack_accepts_the_bundled_file_and_its_automatic_pin_only(self):
        base = Path("compose.yaml")
        base.write_bytes(updater_tag.STACK.read_bytes())
        key = "com.docker.compose.project.config_files"
        self.labels[key] = str(base.absolute())
        with patch.object(deploy, "STACK_TEMPLATE", updater_tag.STACK):
            deploy.select_docker_project()
            self.assertEqual(deploy.BASE, base)
            self.assertEqual(deploy.OVERLAY, Path("compose.override.yaml"))
            self.labels[key] += "," + str(deploy.OVERLAY.absolute())
            deploy.select_docker_project()
            self.assertTrue(deploy.HUB_MODE)
            with patch.dict(self.labels, {key: self.labels[key] + ",/tmp/other.yaml"}), \
                    self.assertRaisesRegex(ValueError, "override"):
                deploy.select_docker_project()
            base.write_text(base.read_text().replace("127.0.0.1:8795", "0.0.0.0:8795"))
            with patch.object(deploy, "compose") as compose, self.assertRaisesRegex(ValueError, "Unsupported"):
                deploy.check_hub_project()
            compose.assert_not_called()

    def test_stack_recovery_preserves_the_default_pin_when_viewer_is_missing(self):
        self.viewers = ""
        Path("compose.yaml").write_bytes(updater_tag.STACK.read_bytes())
        deploy.save({"hub_project": "my-village", "hub_file": "compose.yaml", "pending": TARGET})
        with patch.object(deploy, "STACK_TEMPLATE", updater_tag.STACK):
            deploy.select_docker_project()
        self.assertTrue(deploy.HUB_MODE)
        self.assertEqual((deploy.PROJECT, deploy.OVERLAY), ("my-village", Path("compose.override.yaml")))

    def test_reject_invalid_interval_and_manual_source_changes(self):
        with patch("sys.stderr"), patch.object(deploy, "transaction") as op:
            for value in ("0", "59", "86401", "-1", "5m", "1.1"):
                with patch.dict(os.environ, COCHELPER_UPDATE_INTERVAL=value), self.assertRaises(SystemExit):
                    deploy.main()
            for arg in ("--repository=developer/demo", "--project=other", "--hub-compose=other.yaml"):
                with patch.object(sys, "argv", ["cli", "--docker", "watch", arg]), self.assertRaises(SystemExit):
                    deploy.main()
            op.assert_not_called()


@unittest.skipUnless(shutil.which("docker"), "Requires Docker Compose CLI")
class UpdaterCompose(unittest.TestCase):
    def test_only_updater_receives_daemon_access(self):
        if subprocess.run(["docker", "compose", "version"], capture_output=True).returncode:
            self.skipTest("Compose plugin unavailable")

        def config(name):
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith(("COMPOSE_", "COCHELPER_"))}
            env["PWD"] = str(images.ROOT)
            return json.loads(subprocess.check_output(
                ["docker", "compose", "-f", name, "config", "--format", "json"],
                cwd=images.ROOT, env=env, text=True, timeout=30))

        project = config("compose.updater.yaml")
        self.assertEqual(project["name"], "cochelper-updater")
        self.assertEqual(list(project["services"]), ["updater"])
        service = project["services"]["updater"]
        self.assertEqual(service["restart"], "unless-stopped")
        self.assertEqual(service["environment"]["COCHELPER_UPDATE_INTERVAL"], "600")
        self.assertEqual(service["working_dir"], str(images.ROOT))
        self.assertTrue(service["read_only"])
        self.assertFalse(service.get("privileged"))
        self.assertFalse(service.get("ports"))
        socket = "/var/run/docker.sock"
        self.assertEqual({v["source"]: v["target"] for v in service["volumes"]},
                         {socket: socket, str(images.ROOT): str(images.ROOT)})
        for name in ("compose.hub.yaml", "compose.yaml"):
            app = config(name)
            self.assertNotEqual(project["name"], app["name"])
            self.assertNotIn(socket, json.dumps(app))

        stack = config("compose.all.yaml")
        hub = config("compose.hub.yaml")
        self.assertEqual(stack["name"], hub["name"])
        self.assertEqual(stack["volumes"], hub["volumes"])
        services = stack["services"]
        self.assertEqual(set(services), {"prepare", "viewer", "updater"})
        for name, container in services.items():
            self.assertNotIn("build", container)
            self.assertEqual(socket in json.dumps(container), name == "updater")
            self.assertTrue(container["read_only"])
            self.assertFalse(container.get("privileged"))
        for name in ("prepare", "viewer"):
            self.assertEqual(services[name]["volumes"], hub["services"][name]["volumes"])
        self.assertEqual(services["viewer"]["ports"], hub["services"]["viewer"]["ports"])
        self.assertEqual(services["viewer"]["image"], deploy.HUB_REPO + ":" + deploy.APP)
        self.assertTrue(services["prepare"]["image"].startswith(deploy.HUB_REPO + ":" + deploy.RESOURCES + "@sha256:"))
        self.assertEqual(services["viewer"]["depends_on"]["prepare"]["condition"], "service_completed_successfully")
        self.assertEqual(services["updater"]["depends_on"]["viewer"]["condition"], "service_healthy")
        self.assertEqual(services["updater"]["image"], deploy.HUB_REPO + ":" + updater_tag.tagged_stack()[0])
        self.assertEqual(services["updater"]["restart"], "unless-stopped")
        self.assertEqual(services["updater"]["environment"]["COCHELPER_UPDATE_INTERVAL"], "600")
        self.assertEqual(services["updater"]["working_dir"], str(images.ROOT))
        self.assertEqual(services["updater"]["volumes"], service["volumes"])
        self.assertNotIn("ports", services["updater"])


class Registry(unittest.TestCase):
    def test_updater_reference_and_isolated_build_inputs(self):
        self.assertEqual(updater_tag.tagged_stack()[1], updater_tag.STACK.read_bytes())
        allowlist = images.ROOT / "tools/deploy/Dockerfile.updater.dockerignore"
        self.assertEqual(allowlist.read_text().splitlines(), [
            "**", "!compose.all.yaml", "!tools/deploy/hub_vps.py", "!tools/deploy/stack_release.py",
            "!tools/deploy/stack_update.py"])

    def test_only_curated_files_enter_private_build(self):
        with TemporaryDirectory() as temp:
            stage = Path(temp) / "context"
            stage.mkdir()
            archive = Path(temp) / "package.zip"
            archive.write_bytes(b"example")
            (Path(temp) / ".env").write_text("credential")
            with self.assertRaises(ValueError):
                images.runtime_context(archive, stage)
            self.assertFalse(list(stage.iterdir()))
            with patch.object(images, "PUBLISHED_ARCHIVE", images.bundle.digest(archive)):
                images.runtime_context(archive, stage)
            self.assertEqual({p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file()},
                             {"input.zip", "Dockerfile", "tools/deploy/bundle.py", "tools/deploy/vps_runtime.py",
                              "tools/clash-replay/portable_runtime.py", "tools/village-viewer/intl_equipment.py"})
            self.assertEqual((stage / "input.zip").stat().st_mode & 0o777, 0o400)
            self.assertTrue((images.ROOT / ".dockerignore").read_text().splitlines()[1] == "**")

    def test_versioned_application_publishes_commit_version_then_channel(self):
        image = metadata()
        labels = image["Config"]["Labels"]
        labels["org.opencontainers.image.version"] = "1.2.34"
        self.assertEqual(images.tags_for(image, "app"), ["app-" + SHA, "app-v1.2.34", deploy.APP])
        for value in ("1.0.0-dev", "local", "1.0", "1.2.3/invalid"):
            labels["org.opencontainers.image.version"] = value
            with self.assertRaisesRegex(ValueError, "app version"):
                images.tags_for(image, "app")

    def test_app_build_includes_checkout_version_and_matching_revision(self):
        with patch.object(images, "source_version", return_value={"revision": SHA, "appVersion": "1.2.34"}), \
                patch.object(images.subprocess, "run") as run:
            images.build_app(REPO, SHA)
            args = run.call_args.args[0]
            self.assertIn("APP_VERSION=1.2.34", args)
            self.assertIn("REVISION=" + SHA, args)
            with self.assertRaisesRegex(ValueError, "revision does not match"):
                images.build_app(REPO, "b" * 40)
            run.assert_called_once()

    def test_data_and_app_are_distinct_and_consistent(self):
        self.assertEqual(images.tags_for(metadata(), "app"), ["app-" + SHA, deploy.APP])
        self.assertEqual(images.tags_for(metadata("runtime"), "runtime"), [deploy.RESOURCES])
        self.assertEqual(images.PUBLISHED_ARCHIVE, deploy.ARCHIVE)
        self.assertIn(deploy.ARCHIVE, (images.ROOT / "tools/deploy/Dockerfile.runtime").read_text())
        for tag in (deploy.APP, deploy.RESOURCES):
            self.assertIn(tag, (images.ROOT / "compose.hub.yaml").read_text())
        with self.assertRaises(ValueError):
            images.tags_for(metadata(), "runtime")
        for key in ("io.cochelper.build", "io.cochelper.component", "org.opencontainers.image.revision"):
            candidate = metadata()
            candidate["Config"]["Labels"][key] = "wrong"
            with self.assertRaises(ValueError):
                images.tags_for(candidate, "app")
            with self.assertRaises(ValueError):
                deploy.image_identity(candidate, REPO, "app")
        candidate = metadata("runtime")
        candidate["Config"]["Labels"]["io.cochelper.archive"] = "unknown"
        with self.assertRaises(ValueError):
            deploy.image_identity(candidate, REPO, "runtime")

    def test_reject_unknown_repositories_before_upload(self):
        expected = {"namespace": "developer", "name": "cochelper", "is_private": True}
        for response in (None, {}, {**expected, "is_private": 0}, {**expected, "is_private": "true"},
                         {**expected, "namespace": "stranger"}, {**expected, "name": "different"}):
            with patch.object(images, "hub_request", side_effect=[{"access_token": "jwt"}, response]), \
                    patch.dict(os.environ, DOCKERHUB_TOKEN="test-only"), \
                    patch.object(images.subprocess, "check_output", return_value=json.dumps([metadata()])), \
                    patch.object(images.subprocess, "run") as run, self.assertRaises(ValueError):
                images.publish(REPO, "app", "developer")
            run.assert_not_called()
        with patch.object(images, "hub_request", side_effect=[{"access_token": "jwt"}, expected]):
            self.assertEqual(images.repository_visibility(REPO, "developer", "test-only"), "private")

    def test_pins_digest_only_from_expected_repository(self):
        self.assertEqual(deploy.image_identity(metadata(), REPO, "app")["image"], DIGEST)
        for invalid in ("", "https://other/repo", "repo", "user/example:tag", "host/repo\nother", "-a/b"):
            with self.assertRaises(ValueError):
                images.repo_name(invalid)
            with self.assertRaises(ValueError):
                deploy.check_repo(invalid)
        with self.assertRaises(ValueError):
            deploy.image_identity(metadata(), "other/repo", "app")

    def test_ghcr_defaults_and_digest_pinning(self):
        ghcr = "ghcr.io/" + REPO
        self.assertEqual(images.repo_name(ghcr), ghcr)
        self.assertEqual(deploy.check_repo(ghcr), ghcr)
        self.assertEqual(images.source_label(ghcr), ["--label", "org.opencontainers.image.source=https://github.com/" + REPO])
        self.assertFalse(images.source_label(REPO))
        for name in ("compose.hub.yaml", "compose.zip.yaml"):
            self.assertIn("ghcr.io/sundxfansky/coc_helper", (images.ROOT / name).read_text())
        for invalid in ("ghcr.io/u", "ghcr.io/user/repo:v1", "ghcr.io/o/p/q", "elsewhere.example/o/p"):
            with self.assertRaises(ValueError):
                images.repo_name(invalid)
            with self.assertRaises(ValueError):
                deploy.check_repo(invalid)
        pin = "ghcr.io/" + DIGEST
        meta = dict(metadata(), RepoDigests=[DIGEST, pin])
        self.assertEqual(deploy.image_identity(meta, ghcr, "app")["image"], pin)
        self.assertEqual(deploy.keep_tag(pin), ghcr + ":cochelper-keep-" + "a" * 64)
        meta["RepoDigests"] = ["docker.io/" + pin]
        with self.assertRaisesRegex(ValueError, "digest"):
            deploy.image_identity(meta, ghcr, "app")

    def test_ghcr_requires_explicit_runtime_release_and_does_not_use_hub_visibility(self):
        ghcr = "ghcr.io/" + REPO
        with patch.object(images, "hub_request") as api, patch.object(images.subprocess, "check_output") as inspect:
            for role in ("release", "runtime"):
                with self.assertRaisesRegex(ValueError, "confirm-redistribution"):
                    images.publish(ghcr, role, "developer", use_docker_login=True)
            with self.assertRaisesRegex(ValueError, "visibility"):
                images.publish(ghcr, "app", "developer", visibility="public")
            with self.assertRaisesRegex(ValueError, "only to GHCR"):
                images.publish(REPO, "runtime", "developer", confirm_redistribution=True)
            api.assert_not_called()
            inspect.assert_not_called()

    def test_ghcr_release_uses_only_selected_registry_and_checks_both_images(self):
        ghcr = "ghcr.io/" + REPO
        runtime = json.dumps([dict(metadata("runtime"), Id="runtime-id")])
        app = json.dumps([dict(metadata(), Id="app-id")])
        for logged_in in (False, True):
            pushed = []

            def docker(args, env, check):
                self.assertTrue(check)
                for key in ("GHCR_TOKEN", "DOCKERHUB_TOKEN"):
                    self.assertNotIn(key, env)
                if logged_in:
                    self.assertEqual(env["DOCKER_CONFIG"], "/fixture")
                else:
                    config = json.loads((Path(env["DOCKER_CONFIG"]) / "config.json").read_text())
                    self.assertEqual(config["auths"], {"ghcr.io": {
                        "auth": base64.b64encode(b"developer:fixture-ghcr").decode()}})
                if args[1] == "push":
                    pushed.append(args[2])

            with patch.dict(os.environ, DOCKER_CONFIG="/fixture", DOCKER_HOST="unix:///fake.sock",
                            GHCR_TOKEN="fixture-ghcr", DOCKERHUB_TOKEN="fixture-hub"), \
                    patch.object(images, "hub_request") as api, patch.object(images, "getpass") as prompt, \
                    patch.object(images.subprocess, "check_output", side_effect=[runtime, app]), \
                    patch.object(images, "check_content") as verify, \
                    patch.object(images.subprocess, "run", side_effect=docker):
                images.publish(ghcr, "release", "developer", use_docker_login=logged_in, confirm_redistribution=True)
                api.assert_not_called()
                prompt.assert_not_called()
                self.assertEqual(verify.call_args_list, [call("runtime-id", "runtime"), call("app-id", "app")])
                self.assertEqual(pushed, [ghcr + ":" + tag for tag in (deploy.RESOURCES, "app-" + SHA, deploy.APP)])

    def test_ghcr_rejects_changed_runtime_before_push(self):
        image = json.dumps([dict(metadata("runtime"), Id="runtime-id")])
        with patch.object(images.subprocess, "check_output", side_effect=[image, "incorrect  /input.zip\n"]), \
                patch.object(images.subprocess, "run") as run, self.assertRaisesRegex(ValueError, "archive inside"):
            images.publish("ghcr.io/" + REPO, "runtime", "developer", use_docker_login=True,
                           confirm_redistribution=True)
        run.assert_not_called()

    def test_reject_unknown_adapter_before_docker_build(self):
        def build(folder, **kwargs):
            (folder / "libclash_sim.so").write_bytes(b"wrong")

        with patch("clash_sim.build_worker", side_effect=build), patch.object(images.subprocess, "run") as docker, \
                self.assertRaisesRegex(ValueError, "adapter checksum"):
            images.build_app("ghcr.io/" + REPO, SHA, Path("ndk"))
        docker.assert_called_once()
        self.assertIn("--remove-section=.comment", docker.call_args.args[0])
        self.assertNotEqual(docker.call_args.args[0][0], "docker")

    def test_public_app_only_auto_and_explicit_full_release(self):
        public = {"namespace": "developer", "name": "cochelper", "is_private": False}
        for role, visibility, expected in (
            ("app", "auto", ["app-" + SHA, deploy.APP]),
            ("release", "public", [deploy.RESOURCES, "app-" + SHA, deploy.APP]),
            ("runtime", "public", [deploy.RESOURCES]),
        ):
            def inspect(args):
                name = "runtime" if args[-1].endswith(deploy.RESOURCES) else "app"
                return json.dumps([dict(metadata(name), Id=name)])

            with self.subTest(role=role), patch.dict(os.environ, DOCKERHUB_TOKEN="test", DOCKER_HOST="fake"), \
                    patch.object(images, "hub_request", side_effect=[{"access_token": "jwt"}, public]), \
                    patch.object(images.subprocess, "check_output", side_effect=inspect) as lookups, \
                    patch.object(images, "check_content"), patch.object(images.subprocess, "run") as run:
                images.publish(REPO, role, "developer", visibility=visibility)
            self.assertEqual([c.args[0][2] for c in run.call_args_list if c.args[0][1] == "push"],
                             [REPO + ":" + t for t in expected])
            if role == "app":
                lookups.assert_called_once_with(["docker", "image", "inspect", REPO + ":" + deploy.APP])

    def test_unexpected_public_payload_or_visibility_change_stops_all_pushes(self):
        for role, expected, private in (("runtime", "auto", False), ("app", "private", False),
                                        ("runtime", "public", True), ("app", "public", True)):
            details = {"namespace": "developer", "name": "cochelper", "is_private": private}
            with self.subTest(role=role), patch.dict(os.environ, DOCKERHUB_TOKEN="test"), \
                    patch.object(images, "hub_request", side_effect=[{"access_token": "jwt"}, details]) as api, \
                    patch.object(images.subprocess, "check_output", return_value=json.dumps([metadata(role)])), \
                    patch.object(images.subprocess, "run") as run, self.assertRaises(ValueError):
                images.publish(REPO, role, "developer", visibility=expected, create_public=expected == "public")
            self.assertEqual(api.call_count, 2)
            run.assert_not_called()

    def test_create_public_only_on_explicit_404_and_verify_the_result(self):
        public = {"namespace": "developer", "name": "cochelper", "is_private": False}
        path = "namespaces/developer/repositories/cochelper"
        with patch.object(images, "hub_request", side_effect=[{"access_token": "jwt"},
                          images.HubError(404, path), {"created": True}, public]) as api:
            self.assertEqual(images.repository_visibility(REPO, "developer", "test", create_public=True), "public")
            self.assertEqual([c.args[0] for c in api.call_args_list],
                             ["auth/token", path, "namespaces/developer/repositories", path])
            body = json.loads(api.call_args_list[2].kwargs["data"])
            self.assertFalse(body["is_private"])
            self.assertEqual(body["namespace"] + "/" + body["name"], REPO)
        for status, create in [(404, False), (403, True), (429, True), (500, True)]:
            with patch.object(images, "hub_request", side_effect=[{"access_token": "jwt"},
                              images.HubError(status, path)]) as api, self.assertRaises(images.HubError):
                images.repository_visibility(REPO, "developer", "test", create_public=create)
            self.assertEqual(api.call_count, 2)
        with self.assertRaisesRegex(ValueError, "requires"):
            images.publish(REPO, "app", "developer", create_public=True)

    def test_existing_docker_session_only_uses_anonymous_metadata_for_public_target(self):
        public = {"namespace": "developer", "name": "cochelper", "is_private": False}
        with patch.dict(os.environ, DOCKER_CONFIG="/fixture", DOCKERHUB_TOKEN="unused"), \
                patch.object(images, "getpass") as prompt, patch.object(images, "check_content"), \
                patch.object(images, "hub_request", return_value=public) as api, \
                patch.object(images.subprocess, "check_output", return_value=json.dumps([dict(metadata(), Id="app")])), \
                patch.object(images.subprocess, "run") as run:
            images.publish(REPO, "app", "developer", visibility="public", use_docker_login=True)
            api.assert_called_once_with("namespaces/developer/repositories/cochelper", headers={})
            prompt.assert_not_called()
            self.assertEqual(run.call_args.kwargs["env"]["DOCKER_CONFIG"], "/fixture")
            self.assertNotIn("DOCKERHUB_TOKEN", run.call_args.kwargs["env"])
        for visibility, create in (("auto", False), ("private", False), ("public", True)):
            with self.assertRaisesRegex(ValueError, "existing repository"):
                images.publish(REPO, "app", "developer", use_docker_login=True,
                               visibility=visibility, create_public=create)

    def test_private_publisher_checks_image_by_id_and_drops_credentials(self):
        image = dict(metadata(), Id="sha256:" + "b" * 64)
        secret = "only-in-test"
        calls = []
        config_paths = []

        def docker(args, env=None, check=False):
            self.assertTrue(check)
            self.assertNotIn("DOCKERHUB_TOKEN", os.environ)
            self.assertNotIn(secret, str(args))
            if env is not None:
                self.assertNotIn("DOCKERHUB_TOKEN", env)
                config = Path(env["DOCKER_CONFIG"]) / "config.json"
                self.assertEqual(config.stat().st_mode & 0o777, 0o600)
                self.assertIn("https://index.docker.io/v1/", json.loads(config.read_text())["auths"])
                config_paths.append(config)
            calls.append(args)

        with patch.dict(os.environ, DOCKERHUB_TOKEN=secret, DOCKER_HOST="unix:///fake.sock"), \
                patch.object(images, "repository_visibility", return_value="private") as private, \
                patch.object(images.subprocess, "check_output", return_value=json.dumps([image])), \
                patch.object(images.subprocess, "run", side_effect=docker):
            images.publish(REPO, "app", "developer")
            private.assert_called_once_with(REPO, "developer", secret, create_public=False)
        self.assertIn(image["Id"], calls[0])
        self.assertEqual([args[2] for args in calls if args[1] == "push"],
                         [REPO + ":app-" + SHA, REPO + ":" + deploy.APP])
        self.assertTrue(config_paths)
        self.assertFalse(any(p.exists() for p in config_paths))

    def test_bad_runtime_archive_cannot_be_published_with_good_labels(self):
        image = dict(metadata("runtime"), Id="sha256:" + "c" * 64)
        with patch.dict(os.environ, DOCKERHUB_TOKEN="test"), patch.object(images, "repository_visibility", return_value="private"), \
                patch.object(images.subprocess, "check_output",
                             side_effect=[json.dumps([image]), "incorrect  /input.zip\n"]) as commands, \
                patch.object(images.subprocess, "run") as run, self.assertRaisesRegex(ValueError, "archive inside"):
            images.publish(REPO, "runtime", "developer")
        self.assertIn(image["Id"], commands.call_args.args[0])
        run.assert_not_called()

    def test_one_release_pushes_only_three_expected_tags_and_checks_both_components(self):
        runtime = dict(metadata("runtime"), Id="runtime-id")
        app = dict(metadata(), Id="app-id")
        with patch.dict(os.environ, DOCKERHUB_TOKEN="test", DOCKER_HOST="unix:///fake.sock"), \
                patch.object(images, "repository_visibility", return_value="private") as private, \
                patch.object(images.subprocess, "check_output", side_effect=[json.dumps([runtime]), json.dumps([app])]) as inspect, \
                patch.object(images, "check_content") as verify, patch.object(images.subprocess, "run") as run:
            images.publish(REPO, "release", "developer", source="local/cochelper")
        private.assert_called_once()
        self.assertEqual([c.args[0][-1] for c in inspect.call_args_list],
                         ["local/cochelper:" + deploy.RESOURCES, "local/cochelper:" + deploy.APP])
        self.assertEqual(verify.call_args_list, [call("runtime-id", "runtime"), call("app-id", "app")])
        self.assertEqual([c.args[0][-1] for c in run.call_args_list if c.args[0][1] == "push"],
                         [REPO + ":" + deploy.RESOURCES, REPO + ":app-" + SHA, REPO + ":" + deploy.APP])

    def test_runtime_export_checks_and_never_overwrites(self):
        def copy(args, **_):
            if args[1] == "cp":
                Path(args[-1]).write_bytes(b"test contents")

        image = dict(metadata("runtime"), Id="runtime-id")
        with installation(), patch.object(images.subprocess, "run", side_effect=copy) as run, \
                patch.object(images.subprocess, "check_output", side_effect=[json.dumps([image]), "id"]), \
                self.assertRaisesRegex(ValueError, "integrity check"):
            images.export_runtime(REPO, Path("private.zip"))
        self.assertEqual(run.call_args.args[0], ["docker", "rm", "-v", "id"])
        with installation(), patch.object(images.subprocess, "check_output") as inspect:
            dest = Path("private.zip")
            dest.write_bytes(b"do not touch")
            with self.assertRaisesRegex(ValueError, "overwrite"):
                images.export_runtime(REPO, dest)
            self.assertEqual(dest.read_bytes(), b"do not touch")
            inspect.assert_not_called()

    def test_offline_docker_host_publish_cleans_up_on_error(self):
        image = dict(metadata("runtime"), Id="runtime-id")
        files = []

        def capture(args, env=None, check=False):
            if args[0] == "docker":
                self.assertEqual(args[1:4], ["image", "save", "-o"])
                self.assertEqual(args[-1], "runtime-id")
                files.append(Path(args[4]))
                files[-1].write_bytes(b"image")
            else:
                self.assertEqual(args, ["crane", "push", str(files[0]), REPO + ":" + deploy.RESOURCES,
                                        "--platform", "linux/amd64"])
                files.append(Path(env["DOCKER_CONFIG"]) / "config.json")
                self.assertNotIn("DOCKERHUB_TOKEN", env)
                self.assertTrue(all(f.exists() for f in files))
                raise OSError("simulated outage")

        with patch.dict(os.environ, DOCKERHUB_TOKEN="test", DOCKER_HOST="unix:///fake.sock"), \
                patch.object(images, "repository_visibility", return_value="private"), patch.object(images.shutil, "which", return_value="/usr/bin/crane"), \
                patch.object(images, "check_content"), \
                patch.object(images.subprocess, "check_output", return_value=json.dumps([image])), \
                patch.object(images.subprocess, "run", side_effect=capture), self.assertRaisesRegex(OSError, "simulated"):
            images.publish(REPO, "runtime", "developer", via_crane=True)
        self.assertFalse(any(f.exists() for f in files))

    def test_accept_only_known_overlays(self):
        with installation():
            self.assertIsNone(deploy.first_state(REPO)["current"]["overlay"])
            deploy.OVERLAY.write_text("user custom")
            with self.assertRaisesRegex(ValueError, "Unknown"):
                deploy.first_state(REPO)
            with patch.object(deploy, "UI_PATCH", deploy.checksum("user custom")):
                self.assertEqual(deploy.first_state(REPO)["current"]["overlay"], "user custom")

    def test_switch_failure_restores_old_overlay_and_blocks_digest(self):
        with installation(), patch.object(deploy, "compose"), patch("builtins.print"):
            state = deploy.first_state(REPO)
            with patch.object(deploy, "confirm", side_effect=[RuntimeError("unhealthy"), None]), \
                    self.assertRaisesRegex(RuntimeError, "unhealthy"):
                deploy.activate(state, TARGET)
            self.assertFalse(deploy.OVERLAY.exists())
            current = json.loads(deploy.STATE.read_text())
            self.assertNotIn("pending", current)
            self.assertEqual(current["blocked"], DIGEST)

    def test_interruption_never_overwrites_an_unknown_change(self):
        with installation(), patch.object(deploy, "compose"), patch.object(deploy, "confirm"), patch("builtins.print"):
            state = deploy.first_state(REPO)
            state["pending"] = TARGET
            deploy.OVERLAY.write_text("manually changed")
            with self.assertRaises(ValueError):
                deploy.recover(state)
            self.assertEqual(deploy.OVERLAY.read_text(), "manually changed")
            deploy.OVERLAY.write_text(TARGET["overlay"])
            deploy.recover(state)
            self.assertFalse(deploy.OVERLAY.exists())

    def test_manual_rollback_and_duplicate_pull(self):
        with installation(), patch.object(deploy, "check_project"), patch.object(deploy, "compose"), \
                patch.object(deploy, "confirm"), patch.object(deploy, "health", return_value={"revision": SHA}), \
                patch.object(deploy, "pull", return_value=dict(TARGET)), patch("builtins.print"), \
                patch.object(deploy, "keep_local"):
            state = deploy.first_state(REPO)
            deploy.activate(state, TARGET)
            with patch.object(deploy, "switch") as switch:
                deploy.transaction("update")
                switch.assert_not_called()
            deploy.transaction("rollback")
            self.assertFalse(deploy.OVERLAY.exists())
            with patch.object(deploy, "switch") as switch:
                deploy.transaction("update")
                switch.assert_not_called()

    def test_containerd_previous_digest_survives_channel_replacement(self):
        tag = REPO + ":cochelper-keep-" + "a" * 64
        with installation(), patch.object(deploy, "check_project"), patch.object(deploy, "health", return_value={}), \
                patch.object(deploy, "run") as run, patch.object(deploy, "pull", side_effect=OSError("offline")):
            deploy.save({"repository": REPO, "current": dict(TARGET, overlay=None)})
            with self.assertRaisesRegex(OSError, "offline"):
                deploy.transaction("update")
            self.assertEqual(run.call_args_list, [
                call("docker", "tag", DIGEST, tag),
                call("docker", "image", "inspect", DIGEST, "--format", "{{.Id}}")])
            self.assertNotIn("pending", json.loads(deploy.STATE.read_text()))
            run.reset_mock()
            run.return_value = json.dumps([DIGEST])
            deploy.retire(TARGET, {"current": TARGET, "previous": {}})
            run.assert_not_called()
            deploy.retire(TARGET, {"current": {}, "previous": {}})
            run.assert_called_with("docker", "image", "rm", tag)

    def test_live_battle_before_or_during_pull_defers_activation(self):
        for responses in ([{"liveBusy": True}], [{"liveBusy": False}, {"liveBusy": True}]):
            with installation(), patch.object(deploy, "check_project"), patch("builtins.print"), \
                    patch.object(deploy, "health", side_effect=responses), \
                    patch.object(deploy, "pull", return_value=dict(TARGET)) as pull, \
                    patch.object(deploy, "activate") as change:
                deploy.save({**deploy.first_state(REPO), "resources": "pinned"})
                deploy.transaction("update")
                self.assertEqual(pull.call_count, len(responses) - 1)
                change.assert_not_called()

    def test_offline_project_accepts_both_installers_and_rejects_custom_compose(self):
        versioned = (images.ROOT / "compose.yaml").read_text()
        original = versioned.replace(
            "      args:\n"
            "        APP_VERSION: ${COCHELPER_APP_VERSION:-local}\n"
            "        REVISION: ${COCHELPER_REVISION:-local}\n", "")
        self.assertNotEqual(original, versioned)
        for source in (original, versioned):
            with self.subTest(digest=deploy.checksum(source)), installation():
                deploy.BASE.write_text(source)
                labels = {"com.docker.compose.project.working_dir": str(Path.cwd())}
                with patch.object(deploy, "compose", side_effect=["gateway", "127.0.0.1:8795"]), \
                        patch.object(deploy, "run", return_value=json.dumps(labels)):
                    deploy.check_project()
                deploy.BASE.write_text(source.replace("127.0.0.1:8795", "0.0.0.0:8795"))
                with patch.object(deploy, "compose") as compose, self.assertRaisesRegex(ValueError, "Unsupported"):
                    deploy.check_project()
                compose.assert_not_called()

    def test_first_migration_can_keep_offline_runtime_or_use_a_separate_repository(self):
        for source in (deploy.INSTALLED, "developer/resources", REPO):
            with installation(), patch.object(deploy, "check_project"), patch.object(deploy, "health", return_value={}), \
                    patch.object(deploy, "switch"), patch.object(deploy, "verify_volume") as verify, \
                    patch.object(deploy, "pull", side_effect=[dict(TARGET), "resource-image"]) as pull, \
                    patch("builtins.print"):
                deploy.transaction("migrate", REPO, source)
                saved = json.loads(deploy.STATE.read_text())
                self.assertEqual(saved["runtime_source"], source)
                expected = [call(REPO, "app")]
                if source == deploy.INSTALLED:
                    verify.assert_called_once_with(source)
                    self.assertNotIn("prepare:", saved["current"]["overlay"])
                else:
                    expected.append(call(source, "runtime"))
                    verify.assert_called_once_with("resource-image")
                    self.assertIn("image: resource-image", saved["current"]["overlay"])
                self.assertEqual(pull.call_args_list, expected)
                with self.assertRaisesRegex(ValueError, "runtime source"):
                    deploy.transaction("migrate", REPO, "different/resources")

    def test_offline_adoption_rejects_wrong_zip_and_mounts_both_inputs_read_only(self):
        with installation(), patch.object(deploy, "run") as run:
            deploy.LOCAL_ZIP.write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                deploy.verify_volume(deploy.INSTALLED)
            self.assertEqual(run.call_count, 1)
            with patch.object(deploy, "ARCHIVE", deploy.checksum("invalid")):
                deploy.verify_volume(deploy.INSTALLED)
            command = run.call_args.args
            self.assertEqual(command[command.index("--pull") + 1], "never")
            self.assertIn("cochelper-viewer:19.32.21", command)
            self.assertEqual(len([a for a in command if a.endswith(",readonly")]), 2)
