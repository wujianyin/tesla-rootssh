#!/usr/bin/env python3
import socket
import threading
import time
import select
import sys
from datetime import datetime

LOCAL_SSH_PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 2221
AGENT_LISTEN_PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 22222

standby_lock = threading.Lock()
standby_connections = []

def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)

def is_alive(sock):
    try:
        r, _, x = select.select([sock], [], [sock], 0)
        if x:
            return False
        if r:
            data = sock.recv(1, socket.MSG_PEEK)
            if not data:
                return False
        return True
    except Exception:
        return False

def forward(src, dst):
    try:
        while True:
            data = src.recv(4096)
            if not data:
                break
            dst.sendall(data)
    except Exception:
        pass
    finally:
        try:
            src.close()
        except Exception:
            pass
        try:
            dst.close()
        except Exception:
            pass

def agent_listener():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(('0.0.0.0', AGENT_LISTEN_PORT))
    server.listen(15)
    log(f"[*] Agent listener active on 0.0.0.0:{AGENT_LISTEN_PORT}")
    while True:
        try:
            conn, addr = server.accept()
            with standby_lock:
                while len(standby_connections) >= 5:
                    old = standby_connections.pop(0)
                    try:
                        old.close()
                    except Exception:
                        pass
                standby_connections.append(conn)
                count = len(standby_connections)
            log(f"[+] New agent standby connection from {addr} (Active standby pool: {count})")
        except Exception as e:
            log(f"[!] Agent accept error: {e}")
            time.sleep(1)

def clean_standby():
    with standby_lock:
        alive = []
        for s in standby_connections:
            if is_alive(s):
                alive.append(s)
            else:
                try:
                    s.close()
                except Exception:
                    pass
        standby_connections.clear()
        standby_connections.extend(alive)

def handle_client(client_sock, client_addr):
    # 先等待客户端发送首包（如果是 nc -z 探活，其不发送数据便直接关闭，绝不误消耗 Agent 连接池）
    try:
        client_sock.settimeout(2.0)
        first_data = client_sock.recv(4096)
        client_sock.settimeout(None)
    except Exception:
        try:
            client_sock.close()
        except Exception:
            pass
        return

    if not first_data:
        try:
            client_sock.close()
        except Exception:
            pass
        return

    clean_standby()
    agent_sock = None
    for _ in range(40):
        with standby_lock:
            while standby_connections:
                candidate = standby_connections.pop()
                if is_alive(candidate):
                    agent_sock = candidate
                    break
                else:
                    try:
                        candidate.close()
                    except Exception:
                        pass
        if agent_sock:
            break
        time.sleep(0.1)

    if not agent_sock:
        log(f"[!] Rejected client {client_addr}: No live standby connection from VM! Ensure car-ssh-bridge.service is active on the car.")
        try:
            client_sock.close()
        except Exception:
            pass
        return

    try:
        agent_sock.sendall(first_data)
    except Exception:
        try:
            client_sock.close()
        except Exception:
            pass
        try:
            agent_sock.close()
        except Exception:
            pass
        return

    with standby_lock:
        rem = len(standby_connections)
    log(f"[+] Tunnel paired: Local {client_addr} <--> Remote VM (Remaining standby: {rem})")
    t1 = threading.Thread(target=forward, args=(client_sock, agent_sock), daemon=True)
    t2 = threading.Thread(target=forward, args=(agent_sock, client_sock), daemon=True)
    t1.start()
    t2.start()

def listen_on_port(port):
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.bind(('0.0.0.0', port))
        server.listen(15)
        log(f"[*] Local SSH entrypoint active on 0.0.0.0:{port}")
        while True:
            try:
                client_sock, client_addr = server.accept()
                threading.Thread(target=handle_client, args=(client_sock, client_addr), daemon=True).start()
            except Exception as e:
                log(f"[!] Client accept error on port {port}: {e}")
                time.sleep(0.5)
    except Exception as e:
        log(f"[!] Could not bind port {port}: {e}")

def client_listener():
    ports = [2200, 2221]
    threads = []
    for p in ports:
        t = threading.Thread(target=listen_on_port, args=(p,), daemon=True)
        t.start()
        threads.append(t)
    while True:
        time.sleep(3600)

if __name__ == '__main__':
    t_agent = threading.Thread(target=agent_listener, daemon=True)
    t_agent.start()
    client_listener()
