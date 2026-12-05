import unittest

from dashboard.nothing_theme import (
    calcular_indice_calor,
    classificar_alerta,
    classificar_condicao,
    nome_cidade,
    svg_icone_dot_matrix,
)


class NothingThemeTest(unittest.TestCase):
    def test_nome_cidade_formatado(self) -> None:
        self.assertEqual(nome_cidade("jaboatao_dos_guararapes"), "Jaboatão dos Guararapes")
        self.assertEqual(nome_cidade("petrolina"), "Petrolina")

    def test_classifica_condicoes_climaticas(self) -> None:
        self.assertEqual(classificar_condicao(27.0, 85.0, 4.2), ("rain", "CHUVA FORTE"))
        self.assertEqual(classificar_condicao(26.0, 85.0, 0.0), ("cloudy", "NUBLADO"))
        self.assertEqual(classificar_condicao(34.0, 45.0, 0.0), ("sun", "SOL INTENSO"))

    def test_classifica_alertas(self) -> None:
        msg, _, rotulo = classificar_alerta(36.2, 0.0, 0.0, 40.0)
        self.assertEqual(rotulo, "CALOR ALTO")
        self.assertIn("36.2", msg)

        _, _, rotulo_chuva = classificar_alerta(29.0, 8.5, 40.0, 70.0)
        self.assertEqual(rotulo_chuva, "CHUVA ALTA")

    def test_gera_svg_dot_matrix_para_todos_os_tipos(self) -> None:
        for tipo in ("sun", "partly_cloudy", "cloudy", "rain"):
            svg = svg_icone_dot_matrix(tipo, tamanho=64)
            self.assertIn("<svg", svg)
            self.assertIn("<circle", svg)

    def test_calculo_indice_calor_preserva_nulos(self) -> None:
        self.assertIsNone(calcular_indice_calor(None, 70.0))
        self.assertGreater(calcular_indice_calor(30.0, 80.0), 30.0)


if __name__ == "__main__":
    unittest.main()
