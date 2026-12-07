import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (EN "The Federation", DE "Die Federation") */
export const nav = "A Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "A Federation: muitos servidores, uma análise — como uma plataforma se torna uma rede";

const t: N7 = {
  back: "← Parte 6: Pumps e planeio",
  h1: "Parte 7: A Federation",
  subtitle: "Muitos servidores, uma análise — como uma plataforma se torna uma rede",
  intro:
    "Até agora tudo passava por um único servidor: pumpfoil.org. É cómodo, mas tem um senão: servidor, chaves e dados dependem de um só sítio. Se esse sítio falha, tudo para. E um clube ou outra app que queira participar tem de nos enviar os seus riders. A **Pumpfoil Federation** inverte isto: pumpfoil.org deixa de ser *a* plataforma e passa a ser o **primeiro nó** de uma rede de muitos.",
  why: {
    h: "De que se trata",
    p: "Há um objetivo acima de tudo: **um ranking partilhado cujos números sejam realmente comparáveis** — seja qual for o servidor em que alguém anda, o relógio que usa ou a app com que regista. Além disso:",
    li: [
      "**Nenhum ponto único de falha.** Se um servidor vai abaixo, a comunidade perde um nó, não a rede.",
      "**Soberania dos dados.** Os dados de um clube ou fornecedor ficam no seu próprio servidor, não connosco.",
      "**Código aberto.** Está tudo no GitHub sob a AGPL. Cada nó corre exatamente este código, e as alterações têm de ser publicadas — a base de código continua a ser uma só.",
    ],
  },
  algo: {
    h: "A mesma análise para todos",
    p: "Um ranking só é justo se cada volta for detetada e medida da mesma maneira. Por isso **cada nó calcula com exatamente o mesmo algoritmo** — a deteção de voltas, a deteção de pump e planeio e os sprints das partes 2 a 6.",
    li: [
      "Sobre o código-fonte, os modelos e as tabelas da análise é calculada uma **impressão digital**. Cada nó comunica a sua, e cada registo na rede leva-a consigo.",
      "A versão em vigor está escrita numa **lista assinada**. Uma nova versão é anunciada com **7 dias de antecedência**; durante esse período todos os nós pré-calculam em segundo plano e mudam no mesmo dia. Durante um evento a decorrer nada muda.",
      "Um registo calculado com outra análise deixa de contar nos rankings partilhados quando termina o período de transição.",
    ],
    p2: "Assim ninguém consegue produzir recordes com uma deteção mais *generosa* — nem sequer por engano.",
  },
  nodes: {
    h: "Nós com operadores diferentes",
    p: "Um **nó** é um servidor de pumpfoil completo: base de dados, análise, contas, rankings. Cada operador — uma associação, um clube, um fornecedor de apps — corre o seu.",
    li: [
      "Cada rider tem **exatamente um nó de origem**. É aí que chegam os seus registos, é aí que são analisados e é aí que ficam os dados em bruto. **Os dados GPS em bruto e os valores de aceleração nunca saem do nó de origem.**",
      "Os servidores que pertencem à rede estão escritos numa **lista de servidores assinada**. Só é válida com assinaturas de 2 das 3 chaves raiz, guardadas offline por custódios separados. Um servidor que fornece disparates é retirado pela lista de bloqueio — por inteiro.",
      "Cada operador é responsável pelos seus próprios riders, incluindo no âmbito do RGPD. Não existe base de dados central nem back end de contas partilhado.",
    ],
  },
  rest: {
    h: "Ligação via REST: a app fica, o nó calcula",
    p: "Nem todos os fornecedores querem uma interface web própria. Uma app de treino tem os seus riders, o seu design, a sua integração com relógios — e deve poder participar na mesma. É para isso que existe a **interface REST** do nó:",
    li: [
      "A app envia o registo (FIT, GPX ou TCX) para o **seu próprio nó**.",
      "O nó **analisa-o** — com a mesma deteção que qualquer outro nó — e devolve voltas, distâncias, pumps e sprints.",
      "Se o rider tiver dado o seu acordo, o nó **transfere** os resultados para a rede: assinados, de acordo com as suas definições de privacidade e com marcas de eliminação quando ele apaga alguma coisa.",
    ],
    p2: "Assim a app não tem de reconstruir a análise nem de falar o protocolo da rede. Continua a ser o que é; a análise e a rede ficam a cargo do nó. Para isso um nó pode até correr **headless** — sem qualquer site público, apenas com a interface.",
  },
  consent: {
    h: "Nada sem consentimento",
    p: "Só vai para a rede aquilo que o rider autoriza explicitamente. A predefinição é: **não participar**.",
    li: [
      "**Nível 1:** valores por sessão para os rankings mundiais e o Performance Board.",
      "**Nível 2:** além disso voltas, percurso e fotografias, visíveis em servidores parceiros.",
      "Local, hora exata de início e frequência cardíaca podem ser desligados individualmente (a frequência cardíaca vem desligada de origem). Para riders com menos de 16 anos nada sai.",
      "A revogação tem efeito imediato: marcas de eliminação assinadas retiram os dados de todos os servidores.",
    ],
  },
  next: {
    h: "O que se segue",
    p: "Nas próximas partes: como os servidores confiam uns nos outros (assinaturas, lista de servidores, chaves raiz), como os dados são passados através de nós que não são parceiros diretos e como um servidor de reserva entra em ação quando um nó falha.",
  },
  bild: {
    betreiber: "Operador {x}", weitere: "mais operadores", app: "App {x}", rest: "API REST", knoten: "Nó {x}",
    direkt: "Web · apps · relógios", auswertung: "Análise pumpfoil.org",
    legende: ["Os dados em bruto ficam com o operador — só os resultados são partilhados.", "Cada nó corre a mesma análise.", "As atualizações da análise têm versão e são lançadas antecipadamente em datas fixas."],
    cap: "Cada operador corre o seu próprio nó, e cada nó corre a mesma análise pumpfoil.org. As apps ligam-se através da API REST, o nó faz a análise e comunica com a rede. Na pumpfoil.org não há nenhuma app pelo meio: web, apps e relógios falam diretamente com o nó.",
  },
  alt: {
    dream: "O nosso sonho: todas as plataformas, um ranking. O pumpfoil torna-se descentralizado.",
    email: "Numa frase: como o e-mail, mas para o pumpfoil. Fornecedores diferentes, uma rede.",
    anyApp: "Rankings partilhados: anda com qualquer app, entra no ranking em conjunto. Riders de plataformas diferentes num só ranking.",
    nothingChanges: "Nada muda enquanto não disseres que sim. A tua conta, as tuas apps, as tuas sessões ficam onde estão.",
    oneTick: "A tua escolha, nível 1: um visto e estás no ranking — o diálogo de consentimento com nível 1 e nível 2.",
    gdpr: "Os teus dados: o RGPD é difícil, nós tornamo-lo fácil para ti. Nada é partilhado sem o teu sim.",
  },
};
export default t;
