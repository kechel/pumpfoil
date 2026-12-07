import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Confianza sin centro";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Confianza sin centro: claves, una lista de servidores firmada y justificantes";
const t: N8 = {
  back: "← Parte 7: La Federation",
  h1: "Parte 8: Confianza sin centro",
  subtitle: "Claves, una lista de servidores firmada y justificantes — cómo sabe un nodo a quién creer",
  intro:
    "La parte 7 mostró la idea: muchos servidores independientes, un solo análisis común. De ahí surge una pregunta que toda red tiene que responder: **sin un servidor central, ¿a quién cree un nodo?** ¿Quién puede unirse, qué cifras cuentan y cómo puede estar seguro un nodo de que una sesión viene de verdad del nodo de origen del rider? La respuesta tiene tres partes: cada nodo tiene una **clave**, una **lista de servidores firmada** dice qué claves pertenecen a la red y cada entrada lleva un **justificante** de su nodo de origen.",
  schluessel: {
    h: "Cada nodo tiene una clave",
    p: "Al configurarse, cada nodo genera su propio par de claves (**Ed25519**). La clave privada nunca sale del servidor; la pública es su identidad en la red.",
    li: [
      "**Cada petición entre servidores va firmada** — con la hora (±5 minutos), vinculada al servidor receptor; las peticiones de escritura no se pueden repetir.",
      "Los rechazos también vuelven firmados (bloqueado, no es socio, en la lista de bloqueo). Después, el remitente solo vuelve a preguntar cada 30 minutos.",
      "Cada nodo publica un **manifiesto** firmado: operador, contacto de protección de datos, jurisdicción, país de alojamiento, niveles que ofrece y la versión del acuerdo de red que ha aceptado.",
    ],
  },
  liste: {
    h: "La lista de servidores y las claves raíz",
    p: "Qué claves pertenecen a la red figura en la **lista de servidores**. Solo es válida con las firmas de **2 de las 3 claves raíz**. Sus partes privadas las guardan sin conexión custodios distintos; las partes públicas están fijadas en el código — así cada nodo comprueba la lista por sí mismo y nadie tiene que fiarse de un servidor de descargas.",
    li: [
      "La lista es un **directorio** (servidor, clave, operador, país, hash del manifiesto) y una **lista de bloqueo**.",
      "Solo una **versión superior** sustituye a la actual — una lista antigua no se puede volver a introducir.",
      "Un servidor de la lista solo se acepta con **su** clave de la lista.",
      "Un servidor bloqueado ya no recibe ni entrega nada, tampoco a través de otros nodos, y sus datos se borran en todas partes.",
    ],
    p2: "¿Por qué 2 de 3? Una sola clave perdida o robada no rompe nada: por sí sola no puede firmar una lista ni impedir que la red firme una nueva.",
  },
  arbeit: {
    h: "Una clave de trabajo para la rutina",
    p: "Las claves raíz se usan lo menos posible. Los documentos del día a día — las **versiones del análisis** de la parte 7 y las versiones de código publicadas — los firma una **clave de trabajo**. Las raíces la designan en la lista de servidores, solo para ese fin, y solo ellas pueden sustituirla o revocarla. Si se revoca o caduca, sus documentos dejan de valer al instante.",
  },
  relay: {
    h: "Reenviar datos — sin tener que fiarse del mensajero",
    p: "No todos los nodos son socios directos de todos los demás. Por eso los datos también viajan **a través de nodos intermedios** (relay). El truco: no hace falta fiarse del mensajero.",
    li: [
      "El **nodo de origen firma cada entrada** (un justificante). Los nodos intermedios la reenvían sin cambios — no pueden modificarla ni colar nada que el nodo de origen no haya firmado.",
      "El receptor comprueba la firma con la clave del nodo de origen **de la lista de servidores**. Solo guarda una entrada si el justificante es válido y dice que el rider la comparte en toda la red.",
      "Un justificante reintroducido más tarde no tiene efecto y no se reenvía.",
      "Los detalles (nivel 2) solo viajan por conexiones en las que ambas partes permiten el nivel 2. Los datos de un evento de toda la Federation van **sellados** para el nodo anfitrión (X25519, AES-GCM) — los nodos intermedios no pueden leerlos.",
      "Cada 6 horas, cada nodo de origen firma una lista de lo que tiene en la red. Lo que no figura en ella, los receptores lo borran; sin una lista válida durante 7 días, los datos de ese nodo de origen desaparecen.",
    ],
    p2: "Cada operador decide para su propio nodo si reenvía o no los datos de otros, y puede bloquear un nodo por completo.",
  },
  loeschen: {
    h: "El borrado también viaja",
    p: "Lo que se ha reenviado tiene que poder recuperarse. Por eso el borrado sigue los mismos caminos que los datos:",
    li: [
      "Si un rider borra una sesión, retira su consentimiento o borra su cuenta, el nodo de origen envía **marcas de borrado firmadas**.",
      "Viajan por el mismo camino que los datos — normalmente las copias desaparecen de todas partes en cuestión de minutos.",
      "Las marcas de borrado solo se aceptan con un justificante del nodo de origen, exactamente para ese tipo de borrado.",
    ],
  },
  next: {
    h: "Lo que viene",
    p: "En la parte 9: qué pasa cuando falla un nodo — cómo un servidor de reserva del mismo operador mantiene una copia al día y toma el relevo, y cómo los relojes y las apps lo encuentran por sí solos.",
  },
  bild: {
    wurzeln: "Claves raíz", zweiVonDrei: "firman 2 de 3 · guardadas sin conexión", liste: "Lista de servidores", listeInhalt: "nodos · claves · operadores · bloqueos",
    arbeit: "Clave de trabajo", arbeitInhalt: "versiones del análisis · publicaciones", heimat: "Nodo de origen", weiter: "Nodo intermedio",
    empfaenger: "Nodo receptor", signiert: "firma la entrada", unveraendert: "la reenvía sin cambios", prueft: "comprueba la firma",
    schluesselVon: "clave del nodo de origen", links: "Quién forma parte de la red", rechts: "Cómo viajan los datos", cap:
      "Izquierda: las claves raíz firman la lista de servidores, que nombra cada nodo con su clave; para los documentos de rutina designan una clave de trabajo. Derecha: el nodo de origen firma cada entrada, los nodos intermedios la reenvían sin cambios y el receptor comprueba la firma con la clave del nodo de origen de la lista de servidores.",
  },
  g: {
    knoten: "Nodo {x}", anfrage: "Petición", zeit: "hora ±5 min", an: "a: nodo B", signatur: "firma de A",
    privat: "la clave privada queda aquí", prueft: "comprueba con clave pública de A", wiederholt: "misma petición otra vez → rechazada",
    version: "Versión", server: "Servidor", schluessel: "Clave", betreiber: "Operador", land: "País", gesperrt: "bloqueado",
    signaturen: "firmas", alt: "más antigua", neu: "más reciente", nurHoeher: "solo una versión más alta sustituye a la actual",
    selten: "rara vez · sin conexión", setztEin: "designa · fin · válida hasta", routine: "firma la rutina",
    fassung: "Versión del análisis", freigabe: "Versión de código publicada", entzogen: "revocada → documentos inválidos",
    gastgeber: "Nodo anfitrión", versiegelt: "sellado para el anfitrión", kannNicht: "no puede leerlo", oeffnet: "abre y analiza",
    loescht: "El rider borra", marke: "marca de borrado firmada", weg: "copia borrada", minuten: "normalmente en minutos",
    cap1: "Cada petición lleva la hora, el receptor y la firma del emisor. El receptor la comprueba con la clave pública del emisor; una petición reenviada por segunda vez se rechaza.",
    cap2: "La lista de servidores nombra cada nodo con su clave, su operador y su país, además de los bloqueados. Necesita 2 de las 3 firmas raíz, y solo una versión más alta sustituye a la actual.",
    cap3: "Las claves raíz designan la clave de trabajo una sola vez, para un fin y un periodo. Firma la rutina; si se revoca o caduca, sus documentos dejan de valer al instante.",
    cap4: "Los datos del evento van sellados para el nodo anfitrión. Los nodos intermedios reenvían el paquete sellado, pero no pueden abrirlo.",
    cap5: "Un borrado viaja como marca firmada por los mismos caminos que los datos — las copias desaparecen en todas partes.",
  },
};
export default t;
