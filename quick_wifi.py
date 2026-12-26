"""Short-lived NetworkManager helper. JSON over private pipes, never argv or logs."""

import json
import sys

import gi

gi.require_version("NM", "1.0")
from gi.repository import NM, GLib

SECURITY = getattr(NM, "80211ApSecurityFlags")
AP = getattr(NM, "80211ApFlags")


def security(ap):
    flags = ap.get_rsn_flags() | ap.get_wpa_flags()
    if flags & SECURITY.KEY_MGMT_PSK:
        return "wpa-psk"
    if flags & SECURITY.KEY_MGMT_SAE:
        return "sae"
    if flags & SECURITY.KEY_MGMT_OWE:
        return "owe"
    if flags or ap.get_flags() & AP.PRIVACY:
        return "other"
    return "open"


def call(start, finish, *args):
    # This helper is a child process with a deadline enforced by Qt. Dispatch
    # libnm's updates while waiting, including those preceding each reply.
    loop = GLib.MainLoop()
    completed = []

    def ready(source, job):
        completed.append(job)
        loop.quit()

    start(*args, None, ready)
    loop.run()
    return finish(completed[0])


def wait_for(obj, prop, condition, seconds):
    if condition():
        return
    loop = GLib.MainLoop()
    handler = obj.connect(
        "notify::" + prop, lambda *_: loop.quit() if condition() else None
    )
    limit = GLib.timeout_source_new_seconds(seconds)
    limit.set_callback(lambda *_: loop.quit())
    limit.attach()
    try:
        loop.run()
    finally:
        limit.destroy()
        obj.handler_disconnect(handler)


def scan(device):
    # RequestScan returns when the scan starts. Wait for the cache update.
    old = device.get_last_scan()
    try:
        call(device.request_scan_async, device.request_scan_finish)
    except GLib.Error:
        return False
    wait_for(device, "last-scan", lambda: device.get_last_scan() != old, 9)
    return device.get_last_scan() != old


def networks(device):
    active = device.get_active_access_point()
    saved = sorted(
        device.get_available_connections(),
        key=lambda c: c.get_setting_connection().get_timestamp(),
        reverse=True,
    )
    for ap in device.get_access_points():
        ssid = ap.get_ssid()
        if not ssid or not ssid.get_size():
            continue
        raw = ssid.get_data()
        yield {
            "id": raw.hex(),
            "name": NM.utils_ssid_to_utf8(raw) or "Wi-Fi",
            "path": ap.get_path(),
            "signal": int(ap.get_strength()),
            "auth": security(ap),
            "saved": next((c.get_uuid() for c in saved if ap.connection_valid(c)), ""),
            "active": bool(
                active
                and active.get_path() == ap.get_path()
                and device.get_state() == NM.DeviceState.ACTIVATED
            ),
        }


def new_profile(ssid, auth, password):
    connection = NM.SimpleConnection.new()
    settings = NM.SettingConnection.new()
    settings.props.id = NM.utils_ssid_to_utf8(ssid.get_data()) or "Wi-Fi"
    settings.props.type = "802-11-wireless"
    if not settings.add_permission("user", GLib.get_user_name(), None):
        raise ValueError("permission")
    connection.add_setting(settings)
    wireless = NM.SettingWireless.new()
    wireless.props.ssid = ssid
    connection.add_setting(wireless)
    if auth != "open":
        if auth not in ("wpa-psk", "sae", "owe"):
            raise ValueError("unsupported")
        secret = NM.SettingWirelessSecurity.new()
        secret.props.key_mgmt = auth
        if auth != "owe":
            secret.props.psk = password
        connection.add_setting(secret)
    connection.normalize()
    connection.verify()
    connection.verify_secrets()
    return connection


def join(client, device, ap, request):
    path = ap.get_path()
    saved = request["saved"]
    if saved:
        connection = client.get_connection_by_uuid(saved)
        if not connection or not ap.connection_valid(connection):
            return {"status": "stale"}
        active = call(
            client.activate_connection_async,
            client.activate_connection_finish,
            connection,
            device,
            path,
        )
    else:
        try:
            profile = new_profile(
                ap.get_ssid(), security(ap), request.get("password", "")
            )
        except (ValueError, GLib.Error):
            return {"status": "invalid"}
        # Persist only once authenticated. A failed attempt leaves no bad profile.
        options = GLib.Variant("a{sv}", {"persist": GLib.Variant("s", "volatile")})
        active, _ = call(
            client.add_and_activate_connection2,
            client.add_and_activate_connection2_finish,
            profile,
            device,
            path,
            options,
        )
    state = NM.ActiveConnectionState
    wait_for(
        active,
        "state",
        lambda: (
            active.get_state()
            in (state.ACTIVATED, state.DEACTIVATED, state.DEACTIVATING)
        ),
        40,
    )
    if active.get_state() != state.ACTIVATED:
        return {"status": "failed"}
    if not saved:
        remote = active.get_connection()
        try:
            if not remote or not call(remote.save_async, remote.save_finish):
                return {"status": "temporary"}
        except GLib.Error:
            return {"status": "temporary"}
    return {"status": "connected"}


def execute(request):
    client = NM.Client.new(None)
    if not client.get_nm_running():
        return {"status": "unavailable"}
    devices = [
        d
        for d in client.get_devices()
        if isinstance(d, NM.DeviceWifi) and d.get_managed()
    ]
    if not devices:
        return {"status": "missing"}
    if not client.wireless_hardware_get_enabled():
        return {"status": "blocked"}
    if not client.wireless_get_enabled():
        return {"status": "off"}
    if request["op"] in ("list", "scan"):
        fresh = request["op"] == "list" or all(scan(d) for d in devices)
        return {
            "status": "ready" if fresh else "cached",
            "networks": [item for device in devices for item in networks(device)],
        }
    for device in devices:
        ap = device.get_access_point_by_path(request["path"])
        # Recheck identity and security in case a refresh or roam happened
        # while the password dialog was open.
        if (
            not ap
            or not ap.get_ssid()
            or ap.get_ssid().get_data().hex() != request["id"]
            or security(ap) != request["auth"]
        ):
            continue
        if request["op"] == "disconnect":
            if device.get_active_access_point() == ap and call(
                device.disconnect_async, device.disconnect_finish
            ):
                return {"status": "disconnected"}
        elif request["op"] == "join":
            return join(client, device, ap, request)
    return {"status": "stale"}


if __name__ == "__main__":
    try:
        print(json.dumps(execute(json.load(sys.stdin))))
    except (GLib.Error, ValueError, KeyError, TypeError):
        print(json.dumps({"status": "failed"}))
