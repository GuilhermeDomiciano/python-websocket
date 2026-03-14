
import socket
import selectors
import json
import time
import threading
import sys

PORTA_PADRAO = 9090
TEMPO_EXPIRACAO = 10  
INTERVALO_VARREDURA = 4  


class GerenciadorDeNos:
    """Gerencia o registro e estado dos nós conectados."""

    def __init__(self):
        self._nos = {}  
        self._trava = threading.Lock()

    def registrar(self, identificador: str) -> dict:
        with self._trava:
            if identificador in self._nos:
                return {"status": "erro", "msg": f"Nó '{identificador}' já existe"}
            self._nos[identificador] = time.time()
        return {"status": "ok", "msg": f"Nó '{identificador}' registrado com sucesso"}

    def atualizar_heartbeat(self, identificador: str) -> dict:
        with self._trava:
            if identificador not in self._nos:
                return {"status": "erro", "msg": f"Nó '{identificador}' não encontrado"}
            self._nos[identificador] = time.time()
        return {"status": "ok", "msg": "heartbeat recebido"}

    def listar_ativos(self) -> dict:
        agora = time.time()
        with self._trava:
            ativos = [
                nome for nome, ultimo in self._nos.items()
                if agora - ultimo <= TEMPO_EXPIRACAO
            ]
        return {"status": "ok", "nos_ativos": ativos, "total": len(ativos)}

    def remover(self, identificador: str) -> dict:
        with self._trava:
            if self._nos.pop(identificador, None) is None:
                return {"status": "erro", "msg": f"Nó '{identificador}' não encontrado"}
        return {"status": "ok", "msg": f"Nó '{identificador}' desconectado"}

    def limpar_expirados(self) -> list:
        agora = time.time()
        removidos = []
        with self._trava:
            for nome in list(self._nos):
                if agora - self._nos[nome] > TEMPO_EXPIRACAO:
                    del self._nos[nome]
                    removidos.append(nome)
        return removidos


def processar_requisicao(gerenciador: GerenciadorDeNos, texto: str) -> str:
    try:
        req = json.loads(texto)
    except json.JSONDecodeError:
        return json.dumps({"status": "erro", "msg": "JSON inválido"})

    acao = req.get("action", "").lower()
    nome_no = req.get("node", "")

    if acao == "register":
        if not nome_no:
            return json.dumps({"status": "erro", "msg": "Campo 'node' obrigatório"})
        resultado = gerenciador.registrar(nome_no)

    elif acao == "heartbeat":
        if not nome_no:
            return json.dumps({"status": "erro", "msg": "Campo 'node' obrigatório"})
        resultado = gerenciador.atualizar_heartbeat(nome_no)

    elif acao == "list":
        resultado = gerenciador.listar_ativos()

    elif acao == "disconnect":
        if not nome_no:
            return json.dumps({"status": "erro", "msg": "Campo 'node' obrigatório"})
        resultado = gerenciador.remover(nome_no)

    else:
        resultado = {"status": "erro", "msg": f"Ação desconhecida: '{acao}'"}

    return json.dumps(resultado)


class Servidor:

    def __init__(self, porta: int):
        self.porta = porta
        self.gerenciador = GerenciadorDeNos()
        self.sel = selectors.DefaultSelector()
        self.buffers: dict[socket.socket, str] = {}

    def _aceitar_conexao(self, sock: socket.socket):
        conn, endereco = sock.accept()
        conn.setblocking(False)
        self.buffers[conn] = ""
        self.sel.register(conn, selectors.EVENT_READ, self._receber_dados)
        self._log(f"Nova conexão: {endereco}")

    def _receber_dados(self, conn: socket.socket):
        try:
            dados = conn.recv(4096)
        except (ConnectionResetError, OSError):
            self._desconectar(conn)
            return

        if not dados:
            self._desconectar(conn)
            return

        self.buffers[conn] += dados.decode("utf-8")

        while "\n" in self.buffers[conn]:
            linha, self.buffers[conn] = self.buffers[conn].split("\n", 1)
            resposta = processar_requisicao(self.gerenciador, linha)

            deve_fechar = False
            try:
                req = json.loads(linha)
                if req.get("action", "").lower() == "disconnect":
                    deve_fechar = True
            except json.JSONDecodeError:
                pass

            try:
                conn.sendall((resposta + "\n").encode("utf-8"))
            except (BrokenPipeError, OSError):
                self._desconectar(conn)
                return

            if deve_fechar:
                self._desconectar(conn)
                return

    def _desconectar(self, conn: socket.socket):
        try:
            endereco = conn.getpeername()
            self._log(f"Conexão encerrada: {endereco}")
        except OSError:
            self._log("Conexão encerrada (endereço indisponível)")
        self.sel.unregister(conn)
        self.buffers.pop(conn, None)
        conn.close()

    def _varredura_periodica(self):
        while True:
            time.sleep(INTERVALO_VARREDURA)
            removidos = self.gerenciador.limpar_expirados()
            if removidos:
                self._log(f"Nós expirados: {', '.join(removidos)}")

    def _log(self, texto: str):
        hora = time.strftime("%H:%M:%S")
        print(f"[SERVIDOR {hora}] {texto}")

    def iniciar(self):
        sock_servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock_servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock_servidor.bind(("0.0.0.0", self.porta))
        sock_servidor.listen()
        sock_servidor.setblocking(False)

        self.sel.register(sock_servidor, selectors.EVENT_READ, self._aceitar_conexao)

        t = threading.Thread(target=self._varredura_periodica, daemon=True)
        t.start()

        self._log(f"Aguardando conexões na porta {self.porta}...")
        self._log(f"Expiração de nós: {TEMPO_EXPIRACAO}s sem heartbeat")

        try:
            while True:
                eventos = self.sel.select(timeout=1)
                for chave, _ in eventos:
                    callback = chave.data
                    callback(chave.fileobj)
        except KeyboardInterrupt:
            self._log("Encerrando servidor...")
        finally:
            sock_servidor.close()
            self.sel.close()


if __name__ == "__main__":
    porta = int(sys.argv[1]) if len(sys.argv) > 1 else PORTA_PADRAO
    servidor = Servidor(porta)
    servidor.iniciar()