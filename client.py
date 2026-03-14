import socket
import json
import threading
import time
import sys
import random
import string


PORTA_PADRAO = 9090
HOST_PADRAO = "127.0.0.1"
FREQUENCIA_HEARTBEAT = 3  


def gerar_nome_aleatorio() -> str:
    sufixo = "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
    return f"no-{sufixo}"


class ConexaoServidor:

    def __init__(self, host: str, porta: int):
        self.host = host
        self.porta = porta
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._lock = threading.Lock()
        self.conectado = False

    def conectar(self):
        self._sock.connect((self.host, self.porta))
        self.conectado = True

    def enviar(self, acao: str, no: str = "") -> dict:
        mensagem = {"action": acao}
        if no:
            mensagem["node"] = no

        payload = json.dumps(mensagem) + "\n"

        with self._lock:
            self._sock.sendall(payload.encode("utf-8"))
            resposta = self._ler_resposta()

        try:
            return json.loads(resposta)
        except json.JSONDecodeError:
            return {"status": "erro", "msg": "Resposta inválida do servidor"}

    def _ler_resposta(self) -> str:
        acumulador = ""
        while "\n" not in acumulador:
            pedaco = self._sock.recv(4096)
            if not pedaco:
                raise ConnectionError("Servidor encerrou a conexão")
            acumulador += pedaco.decode("utf-8")
        linha, _ = acumulador.split("\n", 1)
        return linha

    def fechar(self):
        self.conectado = False
        try:
            self._sock.close()
        except OSError:
            pass


def loop_heartbeat(conexao: ConexaoServidor, nome_no: str):
    """Envia heartbeats periódicos em background."""
    while conexao.conectado:
        time.sleep(FREQUENCIA_HEARTBEAT)
        if not conexao.conectado:
            break
        try:
            conexao.enviar("heartbeat", nome_no)
        except Exception:
            break


def exibir_menu(nome_no: str):
    print(f"\n╔══════════════════════════════╗")
    print(f"║  Nó: {nome_no:<23s} ║")
    print(f"╠══════════════════════════════╣")
    print(f"║  1 - Heartbeat manual        ║")
    print(f"║  2 - Ver nós ativos          ║")
    print(f"║  3 - Sair                    ║")
    print(f"╚══════════════════════════════╝")


def main():
    nome_no = sys.argv[1] if len(sys.argv) > 1 else gerar_nome_aleatorio()
    host = sys.argv[2] if len(sys.argv) > 2 else HOST_PADRAO
    porta = int(sys.argv[3]) if len(sys.argv) > 3 else PORTA_PADRAO

    conexao = ConexaoServidor(host, porta)

    print(f"Conectando a {host}:{porta} como '{nome_no}'...")
    try:
        conexao.conectar()
    except ConnectionRefusedError:
        print("ERRO: Servidor não está respondendo. Verifique se ele está rodando.")
        return
    except Exception as erro:
        print(f"ERRO ao conectar: {erro}")
        return

    resp = conexao.enviar("register", nome_no)
    print(f"  → {resp.get('msg', resp)}")
    if resp.get("status") == "erro":
        conexao.fechar()
        return

    th = threading.Thread(target=loop_heartbeat, args=(conexao, nome_no), daemon=True)
    th.start()
    print(f"  → Heartbeat automático ligado (cada {FREQUENCIA_HEARTBEAT}s)\n")

    try:
        while conexao.conectado:
            exibir_menu(nome_no)
            opcao = input("  Escolha: ").strip()

            if opcao == "1":
                resp = conexao.enviar("heartbeat", nome_no)
                print(f"  → {resp.get('msg', resp)}")

            elif opcao == "2":
                resp = conexao.enviar("list")
                nos = resp.get("nos_ativos", [])
                total = resp.get("total", 0)
                if total == 0:
                    print("  Nenhum nó ativo no momento.")
                else:
                    print(f"  Nós ativos ({total}):")
                    for n in nos:
                        marcador = " ◄ eu" if n == nome_no else ""
                        print(f"    - {n}{marcador}")

            elif opcao == "3":
                resp = conexao.enviar("disconnect", nome_no)
                print(f"  → {resp.get('msg', resp)}")
                break

            else:
                print("  Opção inválida, tente novamente.")

    except (KeyboardInterrupt, EOFError):
        print("\n  Encerrando...")
        try:
            conexao.enviar("disconnect", nome_no)
        except Exception:
            pass
    finally:
        conexao.fechar()
        print("  Conexão fechada. Até mais!")


if __name__ == "__main__":
    main()