"""Full-stack release, staging, migration and interruption tests. No registry needed."""

import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import stack_release as channel
import stack_update as stack
import updater_tag


def digest(char):
    return "sha256:" + char * 64


OLD = dict(schema=1, build=190032019, resourceVersion="19.32.18", appVersion="1.0.5", revision="a" * 40,
           app=digest("a"), updater=digest("b"), runtime=digest("c"), archive="1" * 64)
NEW = dict(schema=1, build=190032022, resourceVersion="19.32.21", appVersion="1.0.6", revision="d" * 40,
           app=digest("d"), updater=digest("e"), runtime=digest("f"), archive=channel.ARCHIVE)


def metadata(release, role):
    labels = {"io.cochelper.component": role, "io.cochelper.build": str(release["build"]),
              "io.cochelper.archive": release["archive"], "io.cochelper.stack": "1",
              "org.opencontainers.image.revision": release["revision"],
              "org.opencontainers.image.version": release["appVersion"]}
    return {"Os": "linux", "Architecture": "arm64" if role == "updater" else "amd64",
            "RepoDigests": [channel.image(release, role)], "Config": {"Labels": labels}, "Id": release[role]}


def healthy(release, **kw):
    info = {k: release[k] for k in ("build", "resourceVersion", "revision", "appVersion")}
    info.update(version=release["resourceVersion"], live=True, runtime="docker", engine="libg",
                workers=4, liveSlots=3, liveBusy=False, liveActive=0, liveWaiting=0)
    info.update(kw)
    return info


class ReleaseTests(unittest.TestCase):
    def test_publisher_and_updater_use_the_same_canonical_record(self):
        args = ["stack_release.py", "--version", NEW["appVersion"], "--build", str(NEW["build"]),
                "--revision", NEW["revision"]]
        for role in channel.ROLES:
            args.extend(["--" + role, NEW[role]])
        with patch("sys.argv", args), patch("builtins.print") as output:
            channel.main()
        output.assert_called_once_with(channel.encode(NEW))

    def test_schema_rejects_unsafe_or_ambiguous_inputs(self):
        for change in (dict(extra=True), dict(build=True), dict(schema=1.0), dict(updater=NEW["app"]),
                       dict(archive="../runtime"), dict(revision="latest"), dict(appVersion="1.0.6-rc"),
                       dict(runtime="evil/image@" + NEW["runtime"]), dict(updater="latest\n  privileged: true")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                channel.validate(dict(NEW, **change))
        self.assertTrue(stack.newer(OLD, NEW))
        self.assertFalse(stack.newer(NEW, OLD))
        self.assertTrue(stack.newer(NEW, dict(NEW, appVersion="1.0.10")))
        self.assertNotEqual(channel.identity(NEW), channel.identity(dict(NEW, updater=OLD["updater"])))

    def test_release_pointer_is_not_executed(self):
        labels = {channel.LABEL: channel.encode(NEW), "io.cochelper.component": "stack-release"}
        pointer = {"RepoDigests": [channel.HUB_REPO + "@" + digest("7")], "Config": {"Labels": labels}}
        with patch.object(stack, "run") as docker, patch.object(stack, "inspect_image", return_value=pointer):
            self.assertEqual(stack.fetch(), NEW)
            docker.assert_called_once_with("docker", "pull", "--quiet", "--platform", "linux/amd64",
                                           channel.CHANNEL, timeout=180)
            labels[channel.LABEL] = channel.encode(NEW).replace("{", '{"schema":1,')
            with self.assertRaises(ValueError):
                stack.fetch()

    def test_all_component_identities_are_verified(self):
        for role in channel.ROLES:
            image = metadata(NEW, role)
            channel.verify_image(image, NEW, role)
            with self.assertRaises(ValueError):
                channel.verify_image(image, OLD, role)
            for key in {"app": ("io.cochelper.build", "org.opencontainers.image.revision",
                                "org.opencontainers.image.version"), "runtime": ("io.cochelper.build",
                                "io.cochelper.archive"), "updater": ("io.cochelper.stack",)}[role]:
                with patch.dict(image["Config"]["Labels"], {key: "wrong"}), self.assertRaises(ValueError):
                    channel.verify_image(image, NEW, role)
            image["RepoDigests"] = ["example.org/other@" + NEW[role]]
            with self.assertRaises(ValueError):
                channel.verify_image(image, NEW, role)

    def test_native_checks_and_queue_are_independent_of_bootstrap_build(self):
        for release in OLD, NEW:
            with patch.object(stack, "health", return_value=healthy(release)):
                self.assertTrue(stack.idle(stack.confirm(release, 3)))
                with self.assertRaises(ValueError):
                    stack.confirm(release, 2)
            for field in ("revision", "build", "version", "resourceVersion", "appVersion", "live", "workers",
                          "runtime", "engine"):
                with self.subTest(field=field), patch.object(stack, "health", return_value=healthy(release, **{field: None})), \
                        self.assertRaises(ValueError):
                    stack.confirm(release, 3)
            for change in (dict(liveBusy=True), dict(liveWaiting=1), dict(liveActive=1), dict(liveBusy=None)):
                self.assertFalse(stack.idle(healthy(release, **change)))


class StackTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp)
        self.enterContext(patch.dict(os.environ, {"PWD": str(Path.cwd())}))
        self.enterContext(patch("builtins.print"))
        self.enterContext(patch.object(stack, "STACK_TEMPLATE", updater_tag.STACK))
        stack.BASE.write_bytes(updater_tag.STACK.read_bytes())
        self.state = dict(project="my-site", base=stack.check_directory(), initialArchive=OLD["archive"],
                          slots=3, interval=90, current=OLD, previous=None, blocked=None)
        self.install(self.state)

    def install(self, state):
        stack.save(state)
        stack.write(stack.OVERLAY, stack.overlay(state, state["current"]))

    def stub(self, name, value=None):
        return self.enterContext(patch.object(stack, name, return_value=value))

    def mock_site(self):
        self.stub("viewer", {})
        self.stub("check_viewer", 3)
        self.stub("health", healthy(OLD))
        self.stub("http", b'id="field-focus" function')
        self.stub("run")
        self.stub("fetch", NEW)

    @unittest.skipUnless(shutil.which("docker"), "Docker CLI unavailable")
    def test_real_compose_merge_keeps_one_army_mount_and_a_read_only_runtime(self):
        if subprocess.run(["docker", "compose", "version"], capture_output=True).returncode:
            self.skipTest("Requires Docker Compose")
        for target in (OLD, NEW, dict(OLD, archive="2" * 64)):
            stack.write(stack.OVERLAY, stack.overlay(self.state, target))
            config = json.loads(stack.compose(self.state, "config", "--format", "json"))
            services = config["services"]
            for name, role in (("viewer", "app"), ("prepare", "runtime"), ("updater", "updater")):
                self.assertEqual(services[name]["image"], channel.image(target, role))
                self.assertEqual("docker.sock" in json.dumps(services[name]), name == "updater")
            self.assertEqual(config["volumes"]["armies"]["name"], "my-site_armies")
            key = stack.volume_key(self.state, target)
            self.assertEqual(config["volumes"][key]["name"], stack.volume(self.state, target))
            self.assertEqual([v["source"] for v in services["prepare"]["volumes"]], [key])
            self.assertEqual(services["updater"]["environment"]["COCHELPER_UPDATE_INTERVAL"], "90")
            self.assertEqual(services["viewer"]["environment"]["COCHELPER_LIVE_SLOTS"], "3")
            self.assertCountEqual([(v["source"], v["target"], v.get("read_only", False))
                                   for v in services["viewer"]["volumes"]],
                                  [(key, "/data/local/tmp", True),
                                   ("armies", stack.ARMIES + str(target["build"]), False)])
        self.assertNotEqual(stack.volume(self.state, OLD), stack.volume(self.state, dict(OLD, archive="2" * 64)))

    def test_unknown_files_and_changed_state_fail_closed(self):
        for path in (stack.BASE, stack.OVERLAY, Path(".env")):
            old = stack.read(path)
            stack.write(path, "custom")
            with self.assertRaises(ValueError):
                stack.transaction("update", 90)
            self.assertEqual(stack.read(path), "custom")
            stack.write(path, old)
        stack.save(dict(self.state, project="../another"))
        with self.assertRaises(ValueError):
            stack.load_state()

    def test_battle_during_download_or_queue_defers_before_the_switch(self):
        self.mock_site()
        stage = self.stub("stage")
        switch = self.stub("switch")
        for busy in (dict(liveBusy=True), dict(liveWaiting=1)):
            with patch.object(stack, "health", return_value=healthy(OLD, **busy)):
                stack.transaction("update", 90)
        stage.assert_not_called()
        with patch.object(stack, "health", side_effect=[healthy(OLD), healthy(OLD, liveActive=1)]):
            stack.transaction("update", 90)
        stage.assert_called_once()
        switch.assert_not_called()
        self.assertEqual(stack.load_state(), self.state)

    def test_prepare_failure_never_touches_live_pins(self):
        self.mock_site()
        self.stub("keep_local")
        self.stub("inspect_image").side_effect = [metadata(NEW, role) for role in channel.ROLES]
        self.stub("compose").side_effect = ["", subprocess.CalledProcessError(1, "prepare")]
        switch = self.stub("switch")
        with self.assertRaises(subprocess.CalledProcessError):
            stack.transaction("update", 90)
        switch.assert_not_called()
        self.assertEqual(stack.load_state(), self.state)
        self.assertEqual(set(Path(".").glob("*.yaml")), {stack.BASE, stack.OVERLAY})

    def test_new_viewer_or_updater_failure_restores_all_pins_and_blocks_retry(self):
        self.mock_site()
        self.stub("stage")
        self.stub("confirm").side_effect = lambda target, slots: healthy(target)
        for failure in ("viewer", "updater"):
            self.install(self.state)
            called = []
            def start(state, service):
                stack.load_state()
                called.append(service)
                if service == failure and service not in called[:-1]:
                    raise RuntimeError("bad replacement")
            with patch.object(stack, "start", side_effect=start), self.assertRaises(RuntimeError):
                stack.transaction("update", 90)
            status = stack.load_state()
            self.assertEqual(status["current"], OLD)
            self.assertEqual(status["blocked"], channel.identity(NEW))
            self.assertNotIn("pending", status)
            self.assertEqual(called[-2:], ["viewer", "updater"])
            with patch.object(stack, "activate") as activate:
                stack.transaction("update", 90)
                activate.assert_not_called()
                stack.transaction("retry", 90)
                activate.assert_called_once()

    def test_handoff_is_detached_and_for_updater_changes_only(self):
        self.mock_site()
        compose = self.stub("compose", "worker")
        activate = self.stub("activate")
        self.assertEqual(stack.transaction("watch", 90), "worker")
        self.assertIn("-d", compose.call_args.args)
        self.assertEqual(compose.call_args.args[-2:], ("updater", "handoff"))
        activate.assert_not_called()
        stack.transaction("handoff", 90)
        activate.assert_called_once_with(self.state, NEW, False)
        with patch.object(stack, "fetch", return_value=dict(NEW, updater=OLD["updater"])):
            stack.transaction("watch", 90)
        self.assertEqual(activate.call_count, 2)
        compose.assert_called_once()

    def test_manual_rollback_pins_last_good_set_without_network(self):
        self.mock_site()
        self.stub("stage")
        self.stub("start")
        self.stub("confirm").side_effect = lambda target, slots: healthy(target)
        stack.transaction("update", 90)
        self.assertEqual(stack.load_state()["current"], NEW)
        with patch.object(stack, "fetch", side_effect=AssertionError("no lookup on rollback")):
            stack.transaction("rollback", 90)
        state = stack.load_state()
        self.assertEqual((state["current"], state["previous"]), (OLD, NEW))
        self.assertEqual(state["blocked"], channel.identity(NEW))

    def test_interruption_recovers_even_if_viewer_has_disappeared(self):
        self.mock_site()
        self.stub("start")
        self.stub("confirm", healthy(OLD))
        stack.save(dict(self.state, pending=NEW))
        stack.write(stack.OVERLAY, stack.overlay(self.state, NEW))
        with patch.object(stack, "health", return_value=healthy(NEW, liveWaiting=1)):
            stack.transaction("update", 90)
        self.assertIn("pending", stack.load_state())
        with patch.object(stack, "health", side_effect=OSError("no viewer")):
            stack.transaction("update", 90)
        self.assertEqual(stack.load_state()["current"], OLD)
        self.assertEqual(stack.read(stack.OVERLAY), stack.overlay(self.state, OLD))

    def test_app_only_and_updater_only_do_not_reimport_resources(self):
        self.mock_site()
        self.stub("keep_local")
        self.stub("confirm").side_effect = lambda target, slots: healthy(target)
        for key, expected in (("app", "viewer"), ("updater", "updater")):
            self.install(self.state)
            target = dict(OLD, **{key: NEW[key]})
            with patch.object(stack, "fetch", return_value=target), patch.object(stack, "start") as start, \
                    patch.object(stack, "compose") as compose, \
                    patch.object(stack, "inspect_image", side_effect=[metadata(target, r) for r in channel.ROLES]):
                stack.transaction("update", 90)
                start.assert_called_once()
                self.assertEqual(start.call_args.args[1], expected)
                self.assertEqual([c.args[1] for c in compose.call_args_list], ["config"])

    def test_art_only_revision_stages_a_new_tree_and_restarts_the_same_app(self):
        self.mock_site()
        self.stub("keep_local")
        self.stub("start")
        target = dict(OLD, runtime=digest("9"), archive="8" * 64)
        self.stub("inspect_image").side_effect = [metadata(target, r) for r in channel.ROLES]
        self.stub("fetch", target)
        compose = self.stub("compose", "")
        stack.transaction("update", 90)
        self.assertEqual([c.args[1] for c in compose.call_args_list], ["config", "run"])
        self.assertEqual(compose.call_args.args[-1], "prepare")
        stack.start.assert_called_once()
        self.assertEqual(stack.start.call_args.args[1], "viewer")
        self.assertEqual(stack.load_state()["current"], target)
        self.assertIn("runtime_" + target["archive"], stack.read(stack.OVERLAY))

    def test_cold_cache_pulls_only_the_missing_digest(self):
        self.mock_site()
        self.stub("keep_local")
        self.stub("compose")
        self.stub("inspect_image").side_effect = [metadata(NEW, "app"), subprocess.CalledProcessError(1, "inspect"),
                                                  metadata(NEW, "runtime"), metadata(NEW, "updater")]
        stack.stage(self.state, NEW)
        pulls = [c.args for c in stack.run.call_args_list if c.args[1] == "pull"]
        self.assertEqual(pulls, [("docker", "pull", "--quiet", "--platform", "linux/amd64",
                                  channel.image(NEW, "runtime"))])

    def test_status_reads_pending_state_while_health_is_unavailable(self):
        stack.save(dict(self.state, pending=NEW))
        with patch.object(stack, "health", side_effect=OSError("restarting")), patch("builtins.print") as output:
            stack.transaction("status", 90)
        report = json.loads(output.call_args.args[0])
        self.assertIsNone(report["health"])
        self.assertEqual(report["pending"], NEW)
        self.assertEqual(report["current"], OLD)

    def test_adopt_legacy_stack_without_restarting_the_viewer_or_rewriting_the_base(self):
        stack.STATE.unlink()
        base = stack.read(stack.BASE)
        runtime = next(line.split("@")[1] for line in base.splitlines() if "image:" in line and ":runtime-" in line)
        release = dict(NEW, runtime=runtime)
        pinned = channel.image(release, "app")
        original = f"# Managed by hub_vps.py\nservices:\n  viewer:\n    image: {pinned}\n"
        journal = dict(hub_project="my-site", hub_file="compose.yaml", repository=channel.HUB_REPO,
                       current=dict(image=pinned))
        stack.write(stack.OVERLAY, original)
        stack.write(stack.OLD_STATE, json.dumps(journal))
        self.enterContext(patch.object(stack, "LEGACY", {stack.check_directory()}))
        labels = {stack.PREFIX + "project": "my-site", stack.PREFIX + "project.working_dir": str(Path.cwd()),
                  stack.PREFIX + "project.config_files": str(stack.BASE.absolute()), stack.PREFIX + "service": "viewer"}
        site = {"Config": {"Image": pinned, "Labels": labels, "Env": ["COCHELPER_LIVE_SLOTS=3"]},
                "Image": release["app"],
                "HostConfig": {"PortBindings": {"8795/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8795"}]}},
                "Mounts": [{"Name": "my-site_runtime", "Destination": "/data/local/tmp", "RW": False},
                           {"Name": "my-site_armies", "Destination": stack.ARMIES + str(release["build"]), "RW": True}]}
        self.stub("viewer", site)
        self.stub("health", healthy(release))
        self.stub("compose")
        self.stub("keep_local")
        self.stub("fetch")
        self.stub("start")
        def inspect(ref):
            role = "updater" if ":updater-" in ref else ("runtime" if ref.endswith(runtime) else "app")
            return metadata(release, role)
        self.stub("inspect_image").side_effect = inspect
        with patch.object(stack, "health", return_value=healthy(release, liveBusy=True)), self.assertRaises(ValueError):
            stack.transaction("migrate", 90)
        stack.write(stack.OLD_STATE, json.dumps(dict(journal, pending=True)))
        with self.assertRaises(ValueError):
            stack.transaction("migrate", 90)
        self.assertFalse(stack.STATE.exists())
        self.assertEqual(stack.read(stack.OVERLAY), original)
        stack.write(stack.OLD_STATE, json.dumps(journal))
        stack.transaction("migrate", 90)
        state = stack.load_state()
        self.assertEqual(state["current"], release)
        self.assertEqual(state["slots"], 3)
        self.assertEqual(stack.read(stack.BASE), base)
        self.assertEqual(json.loads(stack.read(stack.OLD_STATE)), journal)
        stack.start.assert_called_once_with(state, "updater")
        stack.fetch.assert_not_called()
