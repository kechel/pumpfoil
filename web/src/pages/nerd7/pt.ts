import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "A Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "A Federation: muitos servidores, uma análise — como uma plataforma vira uma rede";

const t: N7 = {
  back: "← Parte 6: Pumps e planeio",
  h1: "Parte 7: A Federation",
  subtitle: "Muitos servidores, uma análise — como uma plataforma vira uma rede",
  intro:
    "Até agora tudo passava por um único servidor: pumpfoil.org. Isso é prático, mas tem um porém: servidor, chaves e dados dependem de um só lugar. Se ele cai, tudo para. E um clube ou outro app que queira participar precisa mandar seus riders para nós. A **Pumpfoil Federation** inverte isso: pumpfoil.org deixa de ser *a* plataforma e passa a ser o **primeiro nó** de uma rede de muitos.",
  why: {
    h: "Do que se trata",
    p: "Um objetivo vem antes de tudo: **um ranking compartilhado cujos números sejam realmente comparáveis** — não importa em qual servidor alguém anda, com qual relógio ou por qual app grava. Além disso:",
    li: [
      "**Nenhum ponto único de falha.** Se um servidor cai, a comunidade perde um nó, não a rede.",
      "**Soberania dos dados.** Os dados de um clube ou provedor ficam no servidor dele, não com a gente.",
      "**Código aberto.** Tudo está no GitHub sob a AGPL. Cada nó roda exatamente esse código, e as alterações precisam ser publicadas — a base de código continua sendo uma só.",
    ],
  },
  algo: {
    h: "A mesma análise para todos",
    p: "Um ranking só é justo se cada volta for detectada e medida do mesmo jeito. Por isso **cada nó calcula com exatamente o mesmo algoritmo** — a detecção de voltas, a detecção de pump e planeio e os sprints das partes 2 a 6.",
    li: [
      "Sobre o código-fonte, os modelos e as tabelas da análise é calculada uma **impressão digital**. Cada nó informa a sua, e cada registro na rede a carrega junto.",
      "Qual versão vale está escrito numa **lista assinada**. Uma nova versão é anunciada com **7 dias de antecedência**; nesse período todos os nós pré-calculam em segundo plano e mudam no mesmo dia. Durante um evento em andamento nada muda.",
      "Um registro calculado com outra análise deixa de contar nos rankings compartilhados depois do período de transição.",
    ],
    p2: "Assim ninguém consegue gerar recordes com uma detecção mais *generosa* — nem sem querer.",
  },
  nodes: {
    h: "Nós com operadores diferentes",
    p: "Um **nó** é um servidor de pumpfoil completo: banco de dados, análise, contas, rankings. Cada operador — uma associação, um clube, um provedor de app — roda o seu.",
    li: [
      "Cada rider tem **exatamente um nó de origem**. É lá que chegam suas gravações, lá elas são analisadas e lá ficam os dados brutos. **Dados brutos de GPS e valores de aceleração nunca saem do nó de origem.**",
      "Quais servidores fazem parte da rede está escrito numa **lista de servidores assinada**. Ela só vale com assinaturas de 2 das 3 chaves raiz, guardadas offline por custodiantes separados. Um servidor que entrega bobagem é removido pela lista de bloqueio — por inteiro.",
      "Cada operador é responsável pelos seus próprios riders, inclusive perante o RGPD (GDPR). Não existe banco de dados central nem back end de contas compartilhado.",
    ],
  },
  rest: {
    h: "Conexão via REST: o app continua, o nó calcula",
    p: "Nem todo provedor quer uma interface web própria. Um app de treino tem seus riders, seu design, sua integração com relógios — e mesmo assim deve poder participar. Para isso existe a **interface REST** do nó:",
    li: [
      "O app envia a gravação (FIT, GPX ou TCX) para o **seu próprio nó**.",
      "O nó **analisa** — com a mesma detecção de todos os outros nós — e devolve voltas, distâncias, pumps e sprints.",
      "Se o rider concordou, o nó **transfere** os resultados para a rede: assinados, conforme as configurações de privacidade dele e com marcas de exclusão quando ele apaga algo.",
    ],
    p2: "Então o app não precisa reconstruir a análise nem falar o protocolo da rede. Ele continua sendo o que é; análise e rede ficam por conta do nó. Para isso um nó pode até rodar **headless** — sem nenhum site público, só com a interface.",
  },
  consent: {
    h: "Nada sem consentimento",
    p: "Só vai para a rede o que o rider libera de forma explícita. O padrão é: **não participar**.",
    li: [
      "**Nível 1:** números por sessão para os rankings mundiais e o Performance Board.",
      "**Nível 2:** além disso voltas, trajeto e fotos, visíveis em servidores parceiros.",
      "Local, horário exato de início e frequência cardíaca podem ser desligados individualmente (a frequência cardíaca já vem desligada). Para riders com menos de 16 anos nada sai.",
      "A revogação vale na hora: marcas de exclusão assinadas recolhem os dados de todos os servidores.",
    ],
  },
  next: {
    h: "O que vem a seguir",
    p: "Nas próximas partes: como os servidores confiam uns nos outros (assinaturas, lista de servidores, chaves raiz), como os dados são repassados por nós que não são parceiros diretos e como um servidor reserva assume quando um nó cai.",
  },
  bild: {
    betreiber: "Operador {x}", weitere: "mais operadores", app: "App {x}", rest: "API REST", knoten: "Nó {x}",
    direkt: "Web · apps · relógios", auswertung: "Análise pumpfoil.org",
    legende: ["Os dados brutos ficam com o operador — só os resultados são compartilhados.", "Cada nó roda a mesma análise.", "Atualizações da análise são versionadas e distribuídas com antecedência para datas fixas."],
    cap: "Cada operador roda seu próprio nó, e cada nó roda a mesma análise pumpfoil.org. Os apps se conectam pela API REST, o nó faz a análise e conversa com a rede. Na pumpfoil.org não há app no meio: web, apps e relógios falam direto com o nó.",
  },
  alt: {
    dream: "Nosso sonho: todas as plataformas, um ranking. O pumpfoil fica descentralizado.",
    email: "Numa frase: como o e-mail, só que para o pumpfoil. Provedores diferentes, uma rede.",
    anyApp: "Rankings compartilhados: ande com qualquer app, entre no ranking junto. Riders de plataformas diferentes num só ranking.",
    nothingChanges: "Nada muda enquanto você não disser sim. Sua conta, seus apps, suas sessões ficam onde estão.",
    oneTick: "Sua escolha, nível 1: um clique e você está no ranking — o diálogo de consentimento com nível 1 e nível 2.",
    gdpr: "Seus dados: o RGPD é difícil, nós facilitamos para você. Nada é compartilhado sem o seu sim.",
  },
};
export default t;
