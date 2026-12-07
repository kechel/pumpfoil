import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Confiança sem centro";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Confiança sem centro: chaves, uma lista de servidores assinada e comprovativos";

const t: N8 = {
  back: "← Parte 7: A Federation",
  h1: "Parte 8: Confiança sem centro",
  subtitle: "Chaves, uma lista de servidores assinada e comprovativos — como um nó sabe em quem acreditar",
  intro:
    "A parte 7 mostrou a ideia: muitos servidores independentes, uma análise partilhada. Daí resulta uma pergunta a que todas as redes têm de responder: **sem um servidor central, em quem acredita um nó?** Quem pode participar, os números de quem contam, e como pode um nó ter a certeza de que uma sessão vem mesmo do nó de origem do rider? A resposta tem três partes: cada nó tem uma **chave**, uma **lista de servidores assinada** diz que chaves pertencem à rede, e cada registo leva um **comprovativo** do seu nó de origem.",
  schluessel: {
    h: "Cada nó tem uma chave",
    p: "Quando é configurado, cada nó gera o seu próprio par de chaves (**Ed25519**). A chave privada nunca sai do servidor; a pública é a sua identidade na rede.",
    li: [
      "**Cada pedido entre servidores é assinado** — com a hora (±5 minutos), associado ao servidor que o recebe; os pedidos de escrita não podem ser repetidos.",
      "As recusas também chegam assinadas (bloqueado, não é parceiro, na lista de bloqueio). A partir daí o remetente só volta a perguntar a cada 30 minutos.",
      "Cada nó publica um **manifesto** assinado: operador, contacto de privacidade, jurisdição, país de alojamento, os níveis que oferece e a versão do acordo da rede que aceitou.",
    ],
  },
  liste: {
    h: "A lista de servidores e as chaves raiz",
    p: "As chaves que pertencem à rede estão escritas na **lista de servidores**. Só é válida com assinaturas de **2 das 3 chaves raiz**. As partes privadas destas ficam offline com custódios separados; as partes públicas estão fixas no código — assim cada nó verifica a lista por si, ninguém tem de confiar num servidor de transferências.",
    li: [
      "A lista é um **diretório** (servidor, chave, operador, país, hash do manifesto) e uma **lista de bloqueio**.",
      "Só uma **versão mais alta** substitui a atual — uma lista antiga não pode ser reposta.",
      "Um servidor listado só é aceite com a **sua** chave listada.",
      "Um servidor bloqueado deixa de receber e de fornecer o que quer que seja, nem sequer através de outros nós, e os seus dados são eliminados em todo o lado.",
    ],
    p2: "Porquê 2 de 3? Uma única chave perdida ou roubada não estraga nada: sozinha não consegue assinar uma lista nem impedir a rede de assinar uma nova.",
  },
  arbeit: {
    h: "Uma chave de trabalho para a rotina",
    p: "As chaves raiz são usadas o menos possível. Os documentos do dia a dia — as **versões da análise** da parte 7 e as versões de código aprovadas — são assinados por uma **chave de trabalho**. As raízes nomeiam-na na lista de servidores, só para este fim, e só elas a podem substituir ou revogar. Se for revogada ou expirar, os seus documentos deixam imediatamente de valer.",
  },
  relay: {
    h: "Passar dados — sem ter de confiar no mensageiro",
    p: "Nem todos os nós são parceiros diretos de todos os outros. Por isso os dados também viajam **através de nós intermédios** (relay). O truque: não é preciso confiar no mensageiro.",
    li: [
      "O **nó de origem assina cada registo** (um comprovativo). Os nós intermédios passam-no sem alterações — não o conseguem modificar nem introduzir nada que a origem não tenha assinado.",
      "O recetor verifica a assinatura com a chave do nó de origem **da lista de servidores**. Só guarda um registo se o comprovativo for válido e disser que o rider partilha com toda a rede.",
      "Um comprovativo reposto mais tarde não tem efeito e não é passado adiante.",
      "Os detalhes (nível 2) só viajam por ligações em que ambos os lados permitem o nível 2. Os dados de um evento de toda a federação são **selados** para o nó anfitrião (X25519, AES-GCM) — os nós intermédios não os conseguem ler.",
      "A cada 6 horas cada origem assina uma lista do que tem na rede. O que não constar dela, os recetores eliminam; sem uma lista válida há 7 dias, os dados dessa origem desaparecem.",
    ],
    p2: "Cada operador decide para o seu nó se passa adiante dados de outros, e pode bloquear um nó por completo.",
  },
  loeschen: {
    h: "A eliminação também viaja",
    p: "O que foi passado adiante tem de poder ser recuperado. Por isso a eliminação segue os mesmos caminhos que os dados:",
    li: [
      "Se um rider apaga uma sessão, revoga o consentimento ou apaga a conta, o nó de origem envia **marcas de eliminação assinadas**.",
      "Viajam pelo mesmo caminho que os dados — normalmente as cópias desaparecem de todo o lado em poucos minutos.",
      "As marcas de eliminação só são aceites com um comprovativo do nó de origem, exatamente para esse tipo de eliminação.",
    ],
  },
  next: {
    h: "O que se segue",
    p: "Na parte 9: o que acontece quando um nó falha — como um servidor de reserva do mesmo operador mantém uma cópia em funcionamento e entra em ação, e como relógios e apps o encontram sozinhos.",
  },
  bild: {
    wurzeln: "Chaves raiz", zweiVonDrei: "2 de 3 assinam · guardadas offline", liste: "Lista de servidores", listeInhalt: "nós · chaves · operadores · bloqueios",
    arbeit: "Chave de trabalho", arbeitInhalt: "versões da análise · lançamentos", heimat: "Nó de origem", weiter: "Nó intermédio",
    empfaenger: "Nó recetor", signiert: "assina o registo", unveraendert: "passa-o sem alterações", prueft: "verifica a assinatura",
    schluesselVon: "chave do nó de origem", links: "Quem pertence à rede", rechts: "Como viajam os dados", cap:
      "Esquerda: as chaves raiz assinam a lista de servidores, que indica cada nó com a sua chave; para documentos de rotina nomeiam uma chave de trabalho. Direita: o nó de origem assina cada registo, os nós intermédios passam-no sem alterações, o recetor verifica a assinatura com a chave do nó de origem da lista de servidores.",
  },
  g: {
    knoten: "Nó {x}", anfrage: "Pedido", zeit: "hora ±5 min", an: "para: nó B", signatur: "assinatura de A",
    privat: "a chave privada fica aqui", prueft: "verifica com a chave pública de A", wiederholt: "mesmo pedido outra vez → recusado",
    version: "Versão", server: "Servidor", schluessel: "Chave", betreiber: "Operador", land: "País", gesperrt: "bloqueado",
    signaturen: "assinaturas", alt: "mais antiga", neu: "mais recente", nurHoeher: "só uma versão mais alta substitui a atual",
    selten: "raramente · offline", setztEin: "nomeia · fim · válida até", routine: "assina a rotina",
    fassung: "Versão da análise", freigabe: "Versão de código aprovada", entzogen: "revogada → documentos inválidos",
    gastgeber: "Nó anfitrião", versiegelt: "selado para o anfitrião", kannNicht: "não o consegue ler", oeffnet: "abre e analisa",
    loescht: "O rider apaga", marke: "marca de eliminação assinada", weg: "cópia eliminada", minuten: "em geral em poucos minutos",
    cap1: "Cada pedido leva a hora, o destinatário e a assinatura do remetente. O destinatário verifica-a com a chave pública do remetente; um pedido reenviado uma segunda vez é recusado.",
    cap2: "A lista de servidores indica cada nó com a sua chave, o operador e o país, além dos bloqueados. Precisa de 2 das 3 assinaturas raiz, e só uma versão mais alta substitui a atual.",
    cap3: "As chaves raiz nomeiam a chave de trabalho uma vez, para um fim e um período. Ela assina a rotina; se for revogada ou expirar, os seus documentos deixam imediatamente de valer.",
    cap4: "Os dados do evento são selados para o nó anfitrião. Os nós intermédios passam o pacote selado adiante, mas não o conseguem abrir.",
    cap5: "Uma eliminação viaja como marca assinada pelos mesmos caminhos que os dados — as cópias desaparecem de todo o lado.",
  },
};
export default t;
