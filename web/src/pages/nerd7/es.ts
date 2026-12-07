import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (like nav.nerd6 "Pumps and glides"; EN "The Federation", DE "Die Federation") */
export const nav = "La Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "La Federation: muchos servidores, un solo análisis — cómo una plataforma se convierte en una red";
const t: N7 = {
  back: "← Parte 6: Pumps y planeo",
  h1: "Parte 7: La Federation",
  subtitle: "Muchos servidores, un solo análisis — cómo una plataforma se convierte en una red",
  intro:
    "Hasta ahora todo pasaba por un único servidor: pumpfoil.org. Es cómodo, pero tiene una pega: servidor, claves y datos dependen de un solo sitio. Si falla, se para todo. Y un club u otra app que quiera participar tiene que mandarnos a sus riders. La **Pumpfoil Federation** le da la vuelta: pumpfoil.org ya no es *la* plataforma, sino el **primer nodo** de una red de muchos.",
  why: {
    h: "De qué se trata",
    p: "Hay un objetivo por encima de todo: **una clasificación común cuyas cifras sean realmente comparables** — da igual en qué servidor ruede alguien, qué reloj lleve o con qué app grabe. Además:",
    li: [
      "**Ningún punto único de fallo.** Si cae un servidor, la comunidad pierde un nodo, no la red.",
      "**Soberanía de los datos.** Los datos de un club o proveedor están en su propio servidor, no con nosotros.",
      "**Código abierto.** Todo está en GitHub bajo AGPL. Cada nodo ejecuta exactamente este código y los cambios tienen que publicarse — la base de código sigue siendo una sola.",
    ],
  },
  algo: {
    h: "El mismo análisis para todos",
    p: "Una clasificación solo es justa si cada run se detecta y se mide de la misma manera. Por eso **cada nodo calcula con exactamente el mismo algoritmo** — la detección de runs, de pumps y de planeo y los sprints de las partes 2 a 6.",
    li: [
      "Sobre el código fuente, los modelos y las tablas del análisis se calcula una **huella digital**. Cada nodo informa de la suya y cada entrada de la red la lleva consigo.",
      "Qué versión está vigente figura en una **lista firmada**. Una nueva versión se anuncia con **7 días de antelación**; durante ese tiempo todos los nodos precalculan en segundo plano y cambian el mismo día. Durante un evento en curso no cambia nada.",
      "Una entrada calculada con otro análisis deja de contar en las clasificaciones comunes cuando termina el periodo de transición.",
    ],
    p2: "Así nadie puede conseguir récords con una detección más *generosa* — ni siquiera sin querer.",
  },
  nodes: {
    h: "Nodos de distintos operadores",
    p: "Un **nodo** es un servidor pumpfoil completo: base de datos, análisis, cuentas, clasificaciones. Cada operador — una federación deportiva, un club, un proveedor de apps — gestiona el suyo.",
    li: [
      "Cada rider tiene **exactamente un nodo de origen**. Allí llegan sus grabaciones, allí se analizan y allí se quedan los datos brutos. **Los datos GPS brutos y los valores de aceleración nunca salen del nodo de origen.**",
      "Qué servidores forman parte de la red figura en una **lista de servidores firmada**. Solo es válida con las firmas de 2 de las 3 claves raíz, guardadas sin conexión por custodios distintos. Un servidor que entrega disparates queda fuera mediante la lista de bloqueo — entero.",
      "Cada operador es responsable de sus propios riders, también según el RGPD. No hay base de datos central ni back end de cuentas común.",
    ],
  },
  rest: {
    h: "Conexión por REST: la app se queda, el nodo calcula",
    p: "No todos los proveedores quieren su propia web. Una app de entrenamiento tiene sus riders, su diseño, su integración con relojes — y aun así debe poder participar. Para eso está la **interfaz REST** del nodo:",
    li: [
      "La app envía la grabación (FIT, GPX o TCX) a **su propio nodo**.",
      "El nodo **la analiza** — con la misma detección que cualquier otro nodo — y devuelve runs, distancias, pumps y sprints.",
      "Si el rider ha dado su consentimiento, el nodo **transmite** los resultados a la red: firmados, según su configuración de privacidad y con marcas de borrado cuando borra algo.",
    ],
    p2: "La app no tiene que reconstruir el análisis ni hablar el protocolo de la red. Sigue siendo lo que es; del análisis y de la red se encarga el nodo. Un nodo puede funcionar incluso **headless** — sin ninguna web pública, solo con la interfaz.",
  },
  consent: {
    h: "Nada sin consentimiento",
    p: "A la red solo va lo que el rider autoriza expresamente. Por defecto: **no participar**.",
    li: [
      "**Nivel 1:** cifras clave por sesión para las clasificaciones mundiales y el Performance Board.",
      "**Nivel 2:** además runs, track y fotos, visibles en servidores asociados.",
      "La ubicación, la hora exacta de inicio y el pulso se pueden desactivar por separado (el pulso viene desactivado de entrada). Para riders menores de 16 años no sale nada.",
      "Una retirada surte efecto de inmediato: marcas de borrado firmadas retiran los datos de todos los servidores.",
    ],
  },
  next: {
    h: "Lo que viene",
    p: "En las próximas partes: cómo confían los servidores entre sí (firmas, lista de servidores, claves raíz), cómo se reenvían los datos a través de nodos que no son socios directos y cómo un servidor de reserva toma el relevo cuando falla un nodo.",
  },
  bild: {
    betreiber: "Operador {x}", weitere: "más operadores", app: "App {x}", rest: "API REST", knoten: "Nodo {x}",
    direkt: "Web · apps · relojes", auswertung: "Análisis pumpfoil.org",
    legende: ["Los datos brutos se quedan con su operador — solo se comparten resultados.", "Cada nodo calcula con el mismo análisis.", "Las actualizaciones están versionadas y se despliegan con antelación en fechas fijas."],
    cap: "Cada operador gestiona su propio nodo y cada nodo calcula con el mismo análisis pumpfoil.org. Las apps se conectan por la API REST; el nodo hace el análisis y habla con la red. En pumpfoil.org no hay ninguna app intermedia: web, apps y relojes hablan directamente con el nodo.",
  },
  alt: {
    dream: "Nuestro sueño: todas las plataformas, una sola clasificación. El pump foil se descentraliza.",
    email: "En una frase: como el correo electrónico, pero para el pump foil. Distintos proveedores, una sola red.",
    anyApp: "Clasificaciones comunes: rueda con cualquier app, compite con todos. Riders de distintas plataformas en una misma clasificación.",
    nothingChanges: "Nada cambia mientras no digas que sí. Tu cuenta, tus apps y tus sesiones se quedan donde están.",
    oneTick: "Tú eliges, nivel 1: una casilla y ya estás en la clasificación — el diálogo de consentimiento con nivel 1 y nivel 2.",
    gdpr: "Tus datos: el RGPD es complicado, nosotros te lo ponemos fácil. Nada se comparte sin tu sí.",
  },
};
export default t;
