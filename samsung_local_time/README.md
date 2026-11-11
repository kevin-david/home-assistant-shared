# Samsung Local Time

A Home Assistant add-on that answers the Samsung HTTP connectivity request at
`info.cspserver.net/api/v1/connect-test` with an empty response and a current
HTTP Date header.

Some Samsung appliances reset their clocks to 1970 while offline. This can make
them reject the client certificate used by LocalThings. A local response at
this endpoint restored authenticated local reads in tests with a WF45K6500AW
washer and DV45K6500GW dryer. Other models and firmware need testing.

## Setup

The package currently supports amd64 Home Assistant OS installations.

1. Add `https://github.com/kevin-david/home-assistant-shared` to the Home
   Assistant add-on store repositories and install Samsung Local Time.
2. Set `allowed_clients` to the IPv4 source addresses the responder will see.
   The default list is empty. Configure an address before starting the service.
   For a router doing source NAT, use the router's translated source address.
3. Start the add-on and enable its watchdog in Home Assistant.
4. Configure your router to redirect the selected appliances' outbound HTTP
   requests to the Home Assistant host on TCP port 18080. If the appliances
   and host share a subnet, source NAT may be needed so replies return through
   the router. Keep the appliance WAN block enabled.

Router rules are installation-specific and are not included. Scope redirection
to selected appliances and exclude local destinations. The responder accepts
only `GET /api/v1/connect-test` with `Host: info.cspserver.net`; other redirected
HTTP requests will fail. It does not intercept HTTPS. Avoid redirecting all
household HTTP traffic to this service.

Check for HTTP 200 entries in the add-on log, then verify fresh LocalThings
reads with an awake appliance in its monitoring mode. If redirection succeeds
but LocalThings still fails, this clock fix may not explain that failure.

## Operation

The Home Assistant host must have an accurate clock. A clock before
2026-11-11 UTC causes a 503 response without a Date header. This release-date
floor does not verify NTP synchronization.

The listener uses port 18080 and drops to UID/GID 65534 after reading its
configuration. It requests no Home Assistant API access or privileged add-on
permissions. Requests have a five-second total deadline. `/health` is an
unfiltered liveness endpoint and does not check clock synchronization.

Logs contain the requesting IP address, HTTP status and response date. URLs and
request headers are omitted. The package contains no appliance credentials;
runtime IP addresses in your own logs can still identify devices on your LAN.

If the add-on stops, redirected requests fail. To remove it, first remove the
router redirection rules, then stop and uninstall the add-on. Keep any appliance
WAN restrictions you still want.

## Development

From this directory, run `uv run python -m unittest -q`.
The responder uses Python's standard library. The container base is pinned by
digest. The tests exercise the HTTP response and request filtering, including
an invalid host clock and a client that sends incomplete headers slowly.

## License

MIT. See LICENSE in this directory. This license applies to this add-on only.
