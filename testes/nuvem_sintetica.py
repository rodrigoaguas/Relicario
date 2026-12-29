"""Pasta que imita a do OneDrive: arquivos só na nuvem, criados pela API de nuvem do próprio Windows.
O conteúdo chega quando alguém lê o arquivo, e cada pedido fica anotado. Só para os testes, só no Windows."""
import ctypes
import time
from ctypes import POINTER, Structure, c_int32, c_int64, c_ubyte, c_uint16, c_uint32, c_void_p, c_wchar_p
from pathlib import Path

W1601 = 11644473600  # segundos entre 1601 e 1970


class Registro(Structure):
    _fields_ = [("tamanho", c_uint32), ("nome", c_wchar_p), ("versao", c_wchar_p), ("id_raiz", c_void_p), ("n_raiz", c_uint32),
                ("id_arquivo", c_void_p), ("n_arquivo", c_uint32), ("guid", c_ubyte * 16)]


class Politicas(Structure):
    _fields_ = [("tamanho", c_uint32), ("baixar", c_uint16), ("baixar_mod", c_uint16), ("povoar", c_uint16),
                ("povoar_mod", c_uint16), ("sincronia", c_uint32), ("vinculos", c_uint32), ("gestao", c_uint32)]


class Marcador(Structure):
    _fields_ = [("nome", c_wchar_p), ("horas", c_int64 * 4), ("atributos", c_uint32), ("bytes", c_int64), ("id", c_void_p),
                ("n_id", c_uint32), ("opcoes", c_uint32), ("resultado", c_int32), ("usn", c_int64)]


class Chamada(Structure):
    _fields_ = [("tamanho", c_uint32), ("conexao", c_int64), ("contexto", c_void_p), ("volume", c_wchar_p), ("unidade", c_wchar_p),
                ("serie", c_uint32), ("id_raiz", c_int64), ("raiz", c_void_p), ("n_raiz", c_uint32), ("id", c_int64),
                ("bytes", c_int64), ("id_arquivo", c_void_p), ("n_arquivo", c_uint32), ("caminho", c_wchar_p),
                ("transferencia", c_int64), ("prioridade", c_ubyte), ("correlacao", c_void_p), ("processo", c_void_p),
                ("pedido", c_int64)]


class Pedido(Structure):
    _fields_ = [("tamanho", c_uint32), ("_", c_uint32), ("opcoes", c_uint32), ("inicio", c_int64), ("quanto", c_int64)]


class Operacao(Structure):
    _fields_ = [("tamanho", c_uint32), ("tipo", c_uint32), ("conexao", c_int64), ("transferencia", c_int64),
                ("correlacao", c_void_p), ("estado", c_void_p), ("pedido", c_int64)]


class Entrega(Structure):
    _fields_ = [("tamanho", c_uint32), ("_", c_uint32), ("opcoes", c_uint32), ("resultado", c_int32), ("dados", c_void_p), ("inicio", c_int64),
                ("quanto", c_int64)]


Funcao = ctypes.WINFUNCTYPE(None, POINTER(Chamada), POINTER(Pedido))


class Aviso(Structure):
    _fields_ = [("tipo", c_uint32), ("funcao", Funcao)]


class Nuvem:
    """with Nuvem(pasta) as n: n.criar("a.jpg", bytes, mtime). n.pedidos lista os arquivos que foram baixados."""

    def __init__(self, pasta: Path):
        self.pasta, self.conteudos, self.pedidos, self.fora_do_ar, self.demora = pasta, {}, [], False, 0
        self.api = ctypes.WinDLL("cldapi")

    def _conferir(self, resultado: int):
        if resultado < 0:
            raise ctypes.WinError(resultado & 0xFFFF)

    def __enter__(self):
        r = Registro(nome="Relicario testes", versao="1")
        r.tamanho, r.guid = ctypes.sizeof(r), (c_ubyte * 16)(*b"relicario-testes")
        p = Politicas(baixar=2, povoar=3)  # arquivo inteiro de uma vez; a lista da pasta já está completa
        p.tamanho = ctypes.sizeof(p)
        self._conferir(self.api.CfRegisterSyncRoot(c_wchar_p(str(self.pasta)), ctypes.byref(r), ctypes.byref(p), 0))
        self.funcao = Funcao(self._entregar)
        tabela = (Aviso * 2)(Aviso(0, self.funcao), Aviso(0xFFFFFFFF, Funcao()))
        self.conexao = c_int64()
        self._conferir(self.api.CfConnectSyncRoot(c_wchar_p(str(self.pasta)), tabela, None, 4, ctypes.byref(self.conexao)))
        return self

    def __exit__(self, *_):
        self.api.CfDisconnectSyncRoot(self.conexao)
        self._conferir(self.api.CfUnregisterSyncRoot(c_wchar_p(str(self.pasta))))

    def criar(self, nome: str, conteudo: bytes, mtime: float = 1.8e9):
        id_ = ctypes.create_unicode_buffer(nome)
        hora = int((mtime + W1601) * 10**7)
        m = Marcador(nome=nome, horas=(c_int64 * 4)(*[hora] * 4), atributos=0x80, bytes=len(conteudo),
                     id=ctypes.cast(id_, c_void_p), n_id=ctypes.sizeof(id_), opcoes=2)
        self.conteudos[nome] = conteudo
        self._conferir(self.api.CfCreatePlaceholders(c_wchar_p(str(self.pasta)), ctypes.byref(m), 1, 0, None))

    def esvaziar(self, nome: str):
        """Como o "Liberar espaço" do OneDrive: o conteúdo volta a ficar só na nuvem."""
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype, k.CloseHandle.argtypes = c_void_p, [c_void_p]
        alca = k.CreateFileW(c_wchar_p(str(self.pasta / nome)), 0x40000000, 7, None, 3, 0, None)
        try:
            self._conferir(self.api.CfDehydratePlaceholder(c_void_p(alca), c_int64(0), c_int64(-1), 0, None))
        finally:
            k.CloseHandle(alca)

    def _entregar(self, chamada, pedido):
        c, p = chamada.contents, pedido.contents
        nome = ctypes.wstring_at(c.id_arquivo)
        self.pedidos.append(nome)
        time.sleep(self.demora)
        dados = self.conteudos[nome][p.inicio:p.inicio + p.quanto]
        o = Operacao(tipo=0, conexao=c.conexao, transferencia=c.transferencia, pedido=c.pedido)
        o.tamanho = ctypes.sizeof(o)
        e = Entrega(dados=ctypes.cast(ctypes.c_char_p(dados), c_void_p), inicio=p.inicio, quanto=len(dados))
        if self.fora_do_ar:
            e.resultado, e.dados, e.quanto = c_int32(0xC000CF13).value, None, p.quanto  # a nuvem não respondeu
        e.tamanho = ctypes.sizeof(e)
        self.api.CfExecute(ctypes.byref(o), ctypes.byref(e))
