import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Confiança sem centro";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Confiança sem centro: chaves, uma lista de servidores assinada e comprovantes";

const t: N8 = {
  back: "← Parte 7: A Federation",
  h1: "Parte 8: Confiança sem centro",
  subtitle: "Chaves, uma lista de servidores assinada e comprovantes — como um nó sabe em quem acreditar",
  intro:
    "A parte 7 mostrou a ideia: muitos servidores independentes, uma análise compartilhada. Daí surge uma pergunta que toda rede precisa responder: **sem um servidor central, em quem um nó acredita?** Quem pode participar, os números de quem contam, e como um nó tem certeza de que uma sessão vem mesmo do nó de origem do rider? A resposta tem três partes: cada nó tem uma **chave**, uma **lista de servidores assinada** diz quais chaves pertencem à rede, e cada registro carrega um **comprovante** do seu nó de origem.",
  schluessel: {
    h: "Cada nó tem uma chave",
    p: "Ao ser configurado, cada nó gera seu próprio par de chaves (**Ed25519**). A chave privada nunca sai do servidor; a pública é a identidade dele na rede.",
    li: [
      "**Toda requisição entre servidores é assinada** — com o horário (±5 minutos), vinculada ao servidor que recebe; requisições de escrita não podem ser repetidas.",
      "As recusas também voltam assinadas (bloqueado, não é parceiro, na lista de bloqueio). Depois disso o remetente só pergunta de novo a cada 30 minutos.",
      "Cada nó publica um **manifesto** assinado: operador, contato de privacidade, jurisdição, país de hospedagem, os níveis que oferece e a versão do acordo da rede que aceitou.",
    ],
  },
  liste: {
    h: "A lista de servidores e as chaves raiz",
    p: "Quais chaves pertencem à rede está escrito na **lista de servidores**. Ela só vale com assinaturas de **2 das 3 chaves raiz**. As partes privadas delas ficam offline com custodiantes separados; as partes públicas estão fixas no código — assim cada nó verifica a lista sozinho, ninguém precisa confiar num servidor de download.",
    li: [
      "A lista é um **diretório** (servidor, chave, operador, país, hash do manifesto) e uma **lista de bloqueio**.",
      "Só uma **versão mais alta** substitui a atual — uma lista antiga não pode ser reaplicada.",
      "Um servidor listado só é aceito com a **sua** chave listada.",
      "Um servidor bloqueado não recebe nem entrega mais nada, nem por meio de outros nós, e seus dados são apagados em todo lugar.",
    ],
    p2: "Por que 2 de 3? Uma única chave perdida ou roubada não quebra nada: sozinha ela não consegue assinar uma lista nem impedir a rede de assinar uma nova.",
  },
  arbeit: {
    h: "Uma chave de trabalho para a rotina",
    p: "As chaves raiz são usadas o mínimo possível. Os documentos do dia a dia — as **versões da análise** da parte 7 e as versões de código liberadas — são assinados por uma **chave de trabalho**. As raízes a nomeiam na lista de servidores, só para essa finalidade, e só elas podem trocá-la ou revogá-la. Se ela for revogada ou expirar, seus documentos deixam de valer na hora.",
  },
  relay: {
    h: "Repassar dados — sem precisar confiar no mensageiro",
    p: "Nem todo nó é parceiro direto de todos os outros. Por isso os dados também viajam **por nós intermediários** (relay). O truque: não é preciso confiar no mensageiro.",
    li: [
      "O **nó de origem assina cada registro** (um comprovante). Nós intermediários o repassam sem alterar — não conseguem mudá-lo nem infiltrar nada que a origem não tenha assinado.",
      "O receptor verifica a assinatura com a chave do nó de origem **da lista de servidores**. Só armazena um registro se o comprovante for válido e disser que o rider compartilha com toda a rede.",
      "Um comprovante reaplicado mais tarde não tem efeito e não é repassado.",
      "Detalhes (nível 2) só viajam por conexões em que os dois lados permitem o nível 2. Dados de um evento de toda a federação são **lacrados** para o nó anfitrião (X25519, AES-GCM) — nós intermediários não conseguem lê-los.",
      "A cada 6 horas cada origem assina uma lista do que tem na rede. O que não estiver nela, os receptores apagam; sem uma lista válida há 7 dias, os dados dessa origem desaparecem.",
    ],
    p2: "Cada operador decide para o seu nó se repassa dados de outros, e pode bloquear um nó por completo.",
  },
  loeschen: {
    h: "A exclusão também viaja",
    p: "O que foi repassado precisa poder ser recolhido. Por isso a exclusão segue os mesmos caminhos que os dados:",
    li: [
      "Se um rider apaga uma sessão, revoga o consentimento ou apaga a conta, o nó de origem envia **marcas de exclusão assinadas**.",
      "Elas viajam pelo mesmo caminho que os dados — normalmente as cópias somem de todo lugar em poucos minutos.",
      "Marcas de exclusão só são aceitas com um comprovante do nó de origem, exatamente para esse tipo de exclusão.",
    ],
  },
  next: {
    h: "O que vem a seguir",
    p: "Na parte 9: o que acontece quando um nó cai — como um servidor reserva do mesmo operador mantém uma cópia em funcionamento e assume, e como relógios e apps o encontram sozinhos.",
  },
  bild: {
    wurzeln: "Chaves raiz", zweiVonDrei: "2 de 3 assinam · guardadas offline", liste: "Lista de servidores", listeInhalt: "nós · chaves · operadores · bloqueios",
    arbeit: "Chave de trabalho", arbeitInhalt: "versões da análise · lançamentos", heimat: "Nó de origem", weiter: "Nó intermediário",
    empfaenger: "Nó receptor", signiert: "assina o registro", unveraendert: "repassa sem alterar", prueft: "verifica a assinatura",
    schluesselVon: "chave do nó de origem", links: "Quem pertence à rede", rechts: "Como os dados viajam", cap:
      "Esquerda: as chaves raiz assinam a lista de servidores, que nomeia cada nó com sua chave; para documentos de rotina elas nomeiam uma chave de trabalho. Direita: o nó de origem assina cada registro, nós intermediários o repassam sem alterar, o receptor verifica a assinatura com a chave do nó de origem da lista de servidores.",
  },
  g: {
    knoten: "Nó {x}", anfrage: "Requisição", zeit: "horário ±5 min", an: "para: nó B", signatur: "assinatura de A",
    privat: "a chave privada fica aqui", prueft: "verifica com a chave pública de A", wiederholt: "mesma requisição de novo → recusada",
    version: "Versão", server: "Servidor", schluessel: "Chave", betreiber: "Operador", land: "País", gesperrt: "bloqueado",
    signaturen: "assinaturas", alt: "mais antiga", neu: "mais nova", nurHoeher: "só uma versão mais alta substitui a atual",
    selten: "raramente · offline", setztEin: "nomeia · finalidade · válida até", routine: "assina a rotina",
    fassung: "Versão da análise", freigabe: "Versão de código liberada", entzogen: "revogada → documentos inválidos",
    gastgeber: "Nó anfitrião", versiegelt: "lacrado para o anfitrião", kannNicht: "não consegue ler", oeffnet: "abre e analisa",
    loescht: "O rider apaga", marke: "marca de exclusão assinada", weg: "cópia apagada", minuten: "em geral em poucos minutos",
    cap1: "Toda requisição leva o horário, o destinatário e a assinatura do remetente. O destinatário a verifica com a chave pública do remetente; uma requisição reenviada uma segunda vez é recusada.",
    cap2: "A lista de servidores nomeia cada nó com sua chave, operador e país, além dos bloqueados. Ela precisa de 2 das 3 assinaturas raiz, e só uma versão mais alta substitui a atual.",
    cap3: "As chaves raiz nomeiam a chave de trabalho uma vez, para uma finalidade e um período. Ela assina a rotina; revogada ou expirada, seus documentos deixam de valer na hora.",
    cap4: "Dados de evento são lacrados para o nó anfitrião. Nós intermediários repassam o pacote lacrado, mas não conseguem abri-lo.",
    cap5: "Uma exclusão viaja como marca assinada pelos mesmos caminhos que os dados — as cópias somem de todo lugar.",
  },
};
export default t;
