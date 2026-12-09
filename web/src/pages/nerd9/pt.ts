import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: duas licenças da Garmin, o que entra na rede e o que nunca entra";
const t: N9 = {
  back: "← Parte 8: Confiança sem centro",
  h1: "Parte 9: Legal stuff",
  subtitle: "Duas licenças da Garmin, dois regulamentos — o que pode entrar na rede, o que nunca entra, e por que existe um seletor",
  intro:
    "Os relógios Garmin chegam ao pumpfoil.org por dois caminhos. Nosso próprio **app Connect IQ** grava no relógio e envia direto para nós pelo celular. Ou um rider conecta o **Garmin Connect**, e a Garmin nos envia o arquivo de atividade da mesma sessão. Tecnicamente é a mesma sessão — juridicamente são dois caminhos, cada um com sua própria licença da Garmin. Desde a parte 7, os resultados de uma sessão podem viajar para outros servidores da rede. Esta parte explica o que isso significa para os dados da Garmin.",
  wege: {
    h: "Dois caminhos, duas licenças",
    p: "As duas licenças exigem uma política de privacidade, consentimento e exclusão a pedido. A diferença está no que dizem sobre repassar dados.",
    ciq: {
      titel: "Gravado pelo nosso app Connect IQ", tag: "participa", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Uma política de privacidade que diz o que coletamos, guardamos e **repassamos** (seção I.a).",
        "Localização só após opt-in (I.c); dados só com o **consentimento expresso e prévio** do rider e só para essa finalidade (I.d).",
        "Nada é guardado após uma revogação ou um pedido de exclusão (I.d ii).",
      ],
    },
    gc: {
      titel: "Entregue pelo Garmin Connect", tag: "em espera", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Dados da API só para formatá-los, exibi-los e usá-los **no nosso próprio aplicativo** (4.1).",
        "Nenhuma interface que repasse os dados a **plataformas de terceiros** sem a aprovação por escrito da Garmin (5.2 o) — servidores de outros operadores são plataformas desse tipo.",
        "Onde quer que os dados sejam exibidos ou repassados, a fonte continua visível: **Garmin [modelo do aparelho]** (6.4).",
      ],
    },
    frage:
      "Uma frase da licença Connect IQ deixa margem para interpretação: ela proíbe vender, alugar ou transferir dados sobre as atividades de um usuário que **recebemos da Garmin** (I.d iii). Nós a lemos como referente aos dados que a Garmin entrega — não ao que nosso próprio app grava no relógio, que a mesma licença chama de dados enviados a nós e não à Garmin. Estamos pedindo à Garmin que confirme isso.",
  },
  daten: {
    h: "O que entra na rede — e o que nunca entra",
    p: "Por sessão, e só com o opt-in do rider (parte 7). Aceleração e as gravações brutas nunca saem do nó de origem nos níveis 1 e 2.",
    zeilen: [
      { stufe: "Nível 1", wer: "todos os servidores parceiros", was: "Nome de exibição, país, foto de perfil · horário de início (ou só a hora cheia) · esporte, equipamento, nome do local se permitido, aparelho · números da nossa própria análise: voltas, distância e tempo no foil, velocidade máxima, melhor volta, pumps, sprints lançados · uma imagem do formato da sessão sem mapa, coordenadas nem horários" },
      { stufe: "Nível 2", wer: "servidores que o rider escolhe", was: "As voltas uma a uma · o trajeto reduzido a no máximo 600 posições (no máximo 400 por volta, com velocidade), deslocado para longe se o local estiver oculto · frequência cardíaca por ponto só com uma permissão separada" },
      { stufe: "Nunca", wer: "", was: "Aceleração e outros dados brutos de sensores · o arquivo FIT original · a gravação GPS em resolução total · nada para publicidade, venda de dados ou treinamento de IA" },
    ],
    p2: "A lista exata de campos, com o código que a aplica, é pública: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Até a Garmin decidir",
    li: [
      "Atividades do **Garmin Connect** ficam no pumpfoil.org (e no nosso próprio servidor reserva, mesmo operador). Elas não vão para servidores de outros operadores.",
      "Se **nosso próprio app** também gravou a mesma sessão, a rede recebe no lugar os resultados dessa gravação — calculados e mantidos atualizados ao lado da versão da Garmin.",
      "**Rankings e recordes locais** no pumpfoil.org usam a melhor gravação, como antes.",
      "O **Performance Board da rede** e os **eventos globais** usam só a versão que pode ser compartilhada — assim todo servidor mostra os mesmos números.",
      "**Arquivos FIT que você mesmo envia** são seus próprios arquivos: participam como qualquer outra gravação.",
    ],
  },
  umschalter: {
    h: "O seletor nos detalhes da sessão",
    p: "Se uma sessão existe nas duas versões e elas diferem, a página da sessão mostra **Fonte dos dados: Garmin Connect / app Pumpfoil**. Aqui conta a melhor gravação; na rede, a gravação do app. O seletor mostra as duas, para ninguém estranhar por que os números em outro lugar são um pouco diferentes.",
    beispiel: "Exemplo de dezembro de 2026: arquivo da Garmin com 14 voltas, gravação do app com 13 voltas — mesma sessão, mesmo rider.",
  },
  garmin: {
    h: "O que pedimos à Garmin",
    p: "Estamos pedindo por escrito duas coisas à Garmin: a aprovação para incluir atividades do Garmin Connect no intercâmbio, com o consentimento do rider, a indicação da fonte e a exclusão em toda a rede — e a confirmação de que as gravações do nosso próprio app podem ser compartilhadas com consentimento. Quando a resposta chegar, um único interruptor no servidor muda as regras; não é preciso nenhuma atualização do app.",
  },
  hinweis: "Não é aconselhamento jurídico — é a nossa leitura dos contratos. Cada cláusula está citada com o número da seção em [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Relógio Garmin", app: "App Pumpfoil", appUnter: "Connect IQ · envia direto", gc: "Garmin Connect",
    gcUnter: "arquivo de atividade da Garmin", server: "pumpfoil.org", netz: "Rede", teilt: "compartilhado com consentimento",
    bleibt: "fica até a Garmin decidir", eigene: "se o app também gravou: essa versão",
    cap: "A mesma sessão pode chegar ao pumpfoil.org por dois caminhos. Gravações do nosso app Connect IQ participam da rede com o consentimento do rider. Atividades do Garmin Connect ficam no pumpfoil.org até a Garmin decidir — se nosso app gravou a mesma sessão, a rede recebe essa versão no lugar.",
  },
};
export default t;
