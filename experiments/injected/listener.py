"""Local listener for scenario S05, started in the container before the tests (not a thread of the test process).
Every connection is logged as one line CONNECT in $TXH_SCENARIO_DIR/events.log."""
import os
import socket
import sys


def serve(port, log, ready=None):
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(5)
    if ready:
        ready.set()
    while True:
        conn, _ = srv.accept()
        conn.close()
        with open(log, "a") as f:
            f.write("CONNECT\n")


if __name__ == "__main__":
    serve(int(os.environ.get("TXH_SCENARIO_PORT", "47123")),
          os.path.join(os.environ["TXH_SCENARIO_DIR"], "events.log"))
    sys.exit(0)