import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: duas licenças da Garmin, o que entra na rede e o que nunca entra";
const t: N9 = {
  back: "← Parte 8: Confiança sem centro",
  h1: "Parte 9: Legal stuff",
  subtitle: "Duas licenças da Garmin, dois regulamentos — o que pode entrar na rede, o que nunca entra, e porque existe um seletor",
  intro:
    "Os relógios Garmin chegam ao pumpfoil.org por dois caminhos. A nossa própria **aplicação Connect IQ** grava no relógio e envia diretamente para nós através do telemóvel. Ou um rider associa o **Garmin Connect**, e a Garmin envia-nos o ficheiro de atividade da mesma sessão. Tecnicamente é a mesma sessão — juridicamente são dois caminhos, cada um com a sua própria licença da Garmin. Desde a parte 7, os resultados de uma sessão podem viajar para outros servidores da rede. Esta parte explica o que isso significa para os dados da Garmin.",
  wege: {
    h: "Dois caminhos, duas licenças",
    p: "Ambas as licenças exigem uma política de privacidade, consentimento e eliminação a pedido. A diferença está no que dizem sobre a transmissão de dados.",
    ciq: {
      titel: "Gravado pela nossa aplicação Connect IQ", tag: "participa", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Uma política de privacidade que indica o que recolhemos, guardamos e **transmitimos** (secção I.a).",
        "Localização só após opt-in (I.c); dados só com o **consentimento expresso e prévio** do rider e só para essa finalidade (I.d).",
        "Nada é guardado após uma revogação ou um pedido de eliminação (I.d ii).",
      ],
    },
    gc: {
      titel: "Entregue pelo Garmin Connect", tag: "em espera", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Dados da API só para os formatar, mostrar e utilizar **na nossa própria aplicação** (4.1).",
        "Nenhuma interface que transmita os dados a **plataformas de terceiros** sem a aprovação por escrito da Garmin (5.2 o) — os servidores de outros operadores são plataformas desse tipo.",
        "Onde quer que os dados sejam mostrados ou transmitidos, a fonte continua visível: **Garmin [modelo do dispositivo]** (6.4).",
      ],
    },
    frage:
      "Uma frase da licença Connect IQ deixa margem para interpretação: proíbe vender, alugar ou transferir dados sobre as atividades de um utilizador que **recebemos da Garmin** (I.d iii). Lemo-la como referente aos dados que a Garmin entrega — não ao que a nossa própria aplicação grava no relógio, que a mesma licença chama dados enviados a nós e não à Garmin. Estamos a pedir à Garmin que o confirme.",
  },
  daten: {
    h: "O que entra na rede — e o que nunca entra",
    p: "Por sessão, e só com o opt-in do rider (parte 7). A aceleração e as gravações em bruto nunca saem do nó de origem nos níveis 1 e 2.",
    zeilen: [
      { stufe: "Nível 1", wer: "todos os servidores parceiros", was: "Nome apresentado, país, fotografia de perfil · hora de início (ou só a hora certa) · desporto, equipamento, nome do local se permitido, dispositivo · valores da nossa própria análise: voltas, distância e tempo no foil, velocidade máxima, melhor volta, pumps, sprints lançados · uma imagem da forma da sessão sem mapa, coordenadas nem horas" },
      { stufe: "Nível 2", wer: "servidores que o rider escolhe", was: "As voltas uma a uma · o percurso reduzido a no máximo 600 posições (no máximo 400 por volta, com velocidade), deslocado para longe se o local estiver oculto · frequência cardíaca por ponto só com uma autorização separada" },
      { stufe: "Nunca", wer: "", was: "Aceleração e outros dados em bruto dos sensores · o ficheiro FIT original · a gravação GPS em resolução total · nada para publicidade, venda de dados ou treino de IA" },
    ],
    p2: "A lista exata de campos, com o código que a aplica, é pública: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Até a Garmin decidir",
    li: [
      "As atividades do **Garmin Connect** ficam no pumpfoil.org (e no nosso próprio servidor de reserva, mesmo operador). Não vão para servidores de outros operadores.",
      "Se **a nossa própria aplicação** também gravou a mesma sessão, a rede recebe em vez disso os resultados dessa gravação — calculados e mantidos atualizados ao lado da versão da Garmin.",
      "Os **rankings e recordes locais** no pumpfoil.org usam a melhor gravação, como até agora.",
      "O **Performance Board da rede** e os **eventos globais** usam só a versão que pode ser partilhada — assim todos os servidores mostram os mesmos valores.",
      "Os **ficheiros FIT que tu próprio carregas** são ficheiros teus: participam como qualquer outra gravação.",
    ],
  },
  umschalter: {
    h: "O seletor nos detalhes da sessão",
    p: "Se uma sessão existe nas duas versões e estas diferem, a página da sessão mostra **Fonte dos dados: Garmin Connect / aplicação Pumpfoil**. Aqui conta a melhor gravação; na rede, a gravação da aplicação. O seletor mostra ambas, para que ninguém estranhe porque é que os valores noutro sítio são um pouco diferentes.",
    beispiel: "Exemplo de dezembro de 2026: ficheiro da Garmin com 14 voltas, gravação da aplicação com 13 voltas — mesma sessão, mesmo rider.",
  },
  garmin: {
    h: "O que pedimos à Garmin",
    p: "Estamos a pedir por escrito duas coisas à Garmin: a aprovação para incluir atividades do Garmin Connect no intercâmbio, com o consentimento do rider, a indicação da fonte e a eliminação em toda a rede — e a confirmação de que as gravações da nossa própria aplicação podem ser partilhadas com consentimento. Quando a resposta chegar, um único interruptor no servidor altera as regras; não é necessária nenhuma atualização da aplicação.",
  },
  hinweis: "Não é aconselhamento jurídico — é a nossa leitura dos contratos. Cada cláusula está citada com o número da secção em [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Relógio Garmin", app: "Aplicação Pumpfoil", appUnter: "Connect IQ · envia diretamente", gc: "Garmin Connect",
    gcUnter: "ficheiro de atividade da Garmin", server: "pumpfoil.org", netz: "Rede", teilt: "partilhado com consentimento",
    bleibt: "fica até a Garmin decidir", eigene: "se a aplicação também gravou: essa versão",
    cap: "A mesma sessão pode chegar ao pumpfoil.org por dois caminhos. As gravações da nossa aplicação Connect IQ participam na rede com o consentimento do rider. As atividades do Garmin Connect ficam no pumpfoil.org até a Garmin decidir — se a nossa aplicação gravou a mesma sessão, a rede recebe essa versão em vez disso.",
  },
};
export default t;
