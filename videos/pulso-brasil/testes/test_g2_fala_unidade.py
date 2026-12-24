"""G2 chamado direto (os outros testes só o executam em subprocesso): fala sem dígito e comparativo com fonte."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from audio.roteiro import parse
from gates.g2_fala import COMPARATIVOS, checar, falhas_de

DOSSIE = {
    "linhas": [{"id": "L1"}, {"id": "L2"}],
    "derivados": [{"id": "D1"}],
    "comparativos": [],
}


def seg(texto):
    return ("cena", texto, 0.1)


def dossie(**extra):
    return {**DOSSIE, **extra}


class FalaSemDigito(unittest.TestCase):
    def test_fala_limpa_passa_e_o_digito_so_vale_na_exibicao(self):
        roteiro = [seg("O dólar fechou em *{R$ 5,40|cinco reais e quarenta centavos}* ontem.")]
        self.assertEqual(falhas_de(roteiro, parse, dossie()), [])

    def test_digito_na_fala_reprova_com_o_trecho_e_o_indice_do_segmento(self):
        roteiro = [seg("Sem número aqui."), seg("O dólar foi a {5|5} reais.")]
        falhas = falhas_de(roteiro, parse, dossie())
        self.assertEqual(len(falhas), 1)
        self.assertTrue(falhas[0].startswith("seg 001: dígito na fala"), falhas[0])
        self.assertIn("5 reais", falhas[0])

    def test_trecho_citado_comeca_no_inicio_da_fala_e_mostra_a_vizinhanca(self):
        falhas = falhas_de([seg("{7|7} sacas")], parse, dossie())
        self.assertEqual(falhas, ["seg 000: dígito na fala '7 sacas'"])
        # O 9 fica na posição 41 da fala: o recorte vai de 25 antes até 25 depois do dígito.
        fala = "a" * 40 + " 9 " + "b" * 40
        [falha] = falhas_de([seg("a" * 40 + " {9|9} " + "b" * 40)], parse, dossie())
        self.assertEqual(falha, f"seg 000: dígito na fala {fala[16:67]!r}")

    def test_cada_numero_da_fala_e_uma_falha(self):
        roteiro = [seg("Foram 12 e 345 sacas.")]
        self.assertEqual(len(falhas_de(roteiro, parse, dossie())), 2)


class Comparativos(unittest.TestCase):
    def test_palavras_de_comparacao_reconhecidas(self):
        for palavra in ("recorde", "Recordes", "maior", "maiores", "menor", "mínimo", "máximas", "pior",
                        "melhor", "lidera", "liderança", "líder", "líderes", "mais alta", "mais baixos",
                        "inédito", "inéditas"):
            self.assertTrue(COMPARATIVOS.search(f"foi {palavra} do ano"), palavra)
        for palavra in ("maioria", "menorzinho", "recordação", "alto"):
            self.assertIsNone(COMPARATIVOS.search(f"foi {palavra}"), palavra)

    def test_comparativo_sem_entrada_no_dossie_reprova(self):
        roteiro = [seg("A soja teve o maior preço do ano.")]
        falhas = falhas_de(roteiro, parse, dossie())
        self.assertEqual(falhas, ["seg 000: comparativo 'maior' sem entrada em dossie.comparativos"])

    def test_comparativo_com_entrada_e_ids_existentes_passa(self):
        roteiro = [seg("A soja teve o maior preço do ano.")]
        entrada = {"trecho": "maior preço", "ids": ["L1", "D1"]}
        self.assertEqual(falhas_de(roteiro, parse, dossie(comparativos=[entrada])), [])

    def test_trecho_compara_sem_diferenciar_maiusculas(self):
        roteiro = [seg("A soja teve o Maior preço do ano.")]
        entrada = {"trecho": "MAIOR PREÇO", "ids": ["L1"]}
        self.assertEqual(falhas_de(roteiro, parse, dossie(comparativos=[entrada])), [])

    def test_trecho_que_nao_esta_na_fala_nao_cobre(self):
        roteiro = [seg("A soja teve o maior preço do ano.")]
        entrada = {"trecho": "maior volume", "ids": ["L1"]}
        falhas = falhas_de(roteiro, parse, dossie(comparativos=[entrada]))
        self.assertEqual(falhas, ["seg 000: comparativo 'maior' sem entrada em dossie.comparativos"])

    def test_trecho_sem_a_palavra_comparativa_nao_cobre(self):
        roteiro = [seg("A soja teve o maior preço do ano.")]
        entrada = {"trecho": "preço do ano", "ids": ["L1"]}
        self.assertEqual(len(falhas_de(roteiro, parse, dossie(comparativos=[entrada]))), 1)

    def test_entrada_com_id_inexistente_reprova_e_lista_o_que_falta(self):
        entrada = {"trecho": "maior preço", "ids": ["L1", "X9"]}
        falhas = falhas_de([seg("O maior preço.")], parse, dossie(comparativos=[entrada]))
        self.assertEqual(falhas, ["comparativo 'maior preço': ids ausentes no dossiê ['X9']"])

    def test_entrada_sem_ids_reprova(self):
        for entrada in ({"trecho": "maior preço", "ids": []}, {"trecho": "maior preço"}):
            falhas = falhas_de([seg("O maior preço.")], parse, dossie(comparativos=[entrada]))
            self.assertEqual(falhas, ["comparativo 'maior preço': ids ausentes no dossiê (lista vazia)"])

    def test_cada_ocorrencia_precisa_de_cobertura(self):
        roteiro = [seg("O maior preço."), seg("O menor volume.")]
        entrada = {"trecho": "maior preço", "ids": ["L2"]}
        falhas = falhas_de(roteiro, parse, dossie(comparativos=[entrada]))
        self.assertEqual(falhas, ["seg 001: comparativo 'menor' sem entrada em dossie.comparativos"])

    def test_dossie_sem_linhas_nem_derivados_nao_quebra(self):
        entrada = {"trecho": "maior preço", "ids": ["L1"]}
        falhas = falhas_de([seg("O maior preço.")], parse, {"comparativos": [entrada]})
        self.assertEqual(falhas, ["comparativo 'maior preço': ids ausentes no dossiê ['L1']"])
        self.assertEqual(falhas_de([seg("Fala simples.")], parse, {}), [])


class Checar(unittest.TestCase):
    def dossie_em(self, pasta, conteudo):
        caminho = Path(pasta) / "dossie.json"
        caminho.write_text(json.dumps(conteudo), encoding="utf-8")
        return caminho

    def test_aprovado_imprime_o_resumo_e_nao_sai(self):
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stdout(io.StringIO()) as saida:
            checar([seg("Fala simples."), seg("Outra.")], parse, self.dossie_em(pasta, DOSSIE))
        self.assertIn("G2 aprovado: 2 segmentos", saida.getvalue())

    def test_reprovado_lista_cada_falha_e_sai_sem_escrever(self):
        roteiro = [seg("O maior preço, {7|7} sacas.")]
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stderr(io.StringIO()) as erro:
            with self.assertRaises(SystemExit) as ctx:
                checar(roteiro, parse, self.dossie_em(pasta, DOSSIE))
        self.assertIn("G2 reprovado: 2 falha(s); nada foi escrito", str(ctx.exception))
        self.assertEqual(erro.getvalue().count("FALHA "), 2)


if __name__ == "__main__":
    unittest.main()
