-- Visões analíticas criadas depois da carga. Servem de ponto de partida para
-- painéis (Metabase, Superset) ou consultas ad hoc.

-- Indícios com contexto, do mais grave para o menos grave
CREATE OR REPLACE VIEW fairrx.vw_indicios AS
SELECT
    data_compra, estado, municipio, nome_uasg, nome_fornecedor, marca,
    descricao_item, sigla_unidade_fornecimento, quantidade, preco_unitario,
    teto_unitario_max, mediana_mercado, razao_teto, razao_mercado,
    status, confianca, sobrepreco_vs_teto, excesso_vs_mercado
FROM fairrx.compras_analisadas
WHERE status IN ('ACIMA_DO_TETO', 'ACIMA_DO_MERCADO')
ORDER BY (status = 'ACIMA_DO_TETO') DESC, excesso_vs_mercado DESC;

-- Panorama por estado
CREATE OR REPLACE VIEW fairrx.vw_por_estado AS
SELECT
    estado,
    COUNT(*)                                                         AS itens_analisados,
    COUNT(*) FILTER (WHERE status IN ('ACIMA_DO_TETO', 'ACIMA_DO_MERCADO')) AS itens_com_indicio,
    ROUND(SUM(excesso_vs_mercado)::numeric, 2)                       AS excesso_vs_mercado,
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY razao_teto)::numeric, 4) AS razao_mediana_preco_teto
FROM fairrx.compras_analisadas
WHERE status <> 'SEM_REFERENCIA'
GROUP BY estado
ORDER BY excesso_vs_mercado DESC;

-- Quanto do teto da CMED os órgãos realmente pagam, por medicamento
CREATE OR REPLACE VIEW fairrx.vw_preco_vs_teto AS
SELECT
    principio, dose_unidade, forma,
    COUNT(*)                                                                    AS compras,
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY preco_unitario)::numeric, 4) AS preco_mediano,
    ROUND(MAX(teto_unitario_max)::numeric, 4)                                   AS teto_unitario,
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY razao_teto)::numeric, 4)  AS razao_mediana
FROM fairrx.compras_analisadas
WHERE teto_unitario_max IS NOT NULL
GROUP BY principio, dose_unidade, forma
ORDER BY compras DESC;
