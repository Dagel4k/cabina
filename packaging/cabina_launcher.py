"""Lanzador de Cabina para el ejecutable de Windows (PyInstaller).

Doble clic -> arranca el servidor local y abre el navegador. Si Cabina ya está
abierta (puerto ocupado), solo abre el navegador en vez de fallar.
"""

import socket
import sys
import webbrowser

HOST, PORT = "127.0.0.1", 8765


def port_busy():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind((HOST, PORT))
        return False
    except OSError:
        return True
    finally:
        s.close()


def main():
    url = f"http://{HOST}:{PORT}"
    if port_busy():
        print("Cabina ya está abierta. Abriendo el navegador...")
        webbrowser.open(url)
        return
    print("Cabina — control de la DJI Osmo Pocket 4 desde la PC")
    print(f"Abriendo {url}")
    print("Deja esta ventana abierta mientras usas Cabina. Ciérrala para salir.\n")
    sys.argv = [sys.argv[0], "--host", HOST, "--port", str(PORT)]
    from cabina.__main__ import main as run

    run()


if __name__ == "__main__":
    main()
