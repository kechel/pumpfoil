import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: dos licencias de Garmin, qué entra en la red y qué nunca";
const t: N9 = {
  back: "← Parte 8: Confianza sin centro",
  h1: "Parte 9: Legal stuff",
  subtitle: "Dos licencias de Garmin, dos reglamentos — qué puede entrar en la red, qué nunca, y por qué hay un selector",
  intro:
    "Los relojes Garmin llegan a pumpfoil.org por dos caminos. Nuestra propia **app de Connect IQ** graba en el reloj y sube directamente a nosotros a través del móvil. O bien un rider vincula **Garmin Connect**, y Garmin nos envía el archivo de actividad de la misma salida. Técnicamente es la misma salida — jurídicamente son dos caminos, cada uno con su propia licencia de Garmin. Desde la parte 7, los resultados de una salida pueden viajar a otros servidores de la red. Esta parte explica lo que eso significa para los datos de Garmin.",
  wege: {
    h: "Dos caminos, dos licencias",
    p: "Ambas licencias exigen una política de privacidad, consentimiento y borrado a petición. La diferencia está en lo que dicen sobre la cesión de datos.",
    ciq: {
      titel: "Grabado con nuestra app de Connect IQ", tag: "participa", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Una política de privacidad que indica qué recogemos, guardamos y **cedemos** (sección I.a).",
        "La ubicación solo tras opt-in (I.c); los datos solo con el **consentimiento expreso y previo** del rider y solo para ese fin (I.d).",
        "Nada se guarda tras una revocación o una solicitud de borrado (I.d ii).",
      ],
    },
    gc: {
      titel: "Entregado por Garmin Connect", tag: "en espera", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Los datos de la API solo para formatearlos, mostrarlos y usarlos **en nuestra propia aplicación** (4.1).",
        "Ninguna interfaz que pase los datos a **plataformas de terceros** sin la aprobación por escrito de Garmin (5.2 o) — los servidores de otros operadores son plataformas de ese tipo.",
        "Allí donde los datos se muestren o se cedan, la fuente sigue visible: **Garmin [modelo del dispositivo]** (6.4).",
      ],
    },
    frage:
      "Una frase de la licencia de Connect IQ deja margen de interpretación: prohíbe vender, alquilar o transferir datos sobre las actividades de un usuario que **recibimos de Garmin** (I.d iii). La leemos como referida a los datos que entrega Garmin — no a lo que nuestra propia app graba en el reloj, que la misma licencia llama datos enviados a nosotros y no a Garmin. Pedimos a Garmin que lo confirme.",
  },
  daten: {
    h: "Qué entra en la red — y qué nunca",
    p: "Por sesión, y solo con el opt-in del rider (parte 7). La aceleración y las grabaciones en bruto nunca salen del nodo de origen en los niveles 1 y 2.",
    zeilen: [
      { stufe: "Nivel 1", wer: "todos los servidores asociados", was: "Nombre visible, país, foto de perfil · hora de inicio (o solo la hora en punto) · deporte, equipo, nombre del lugar si está permitido, dispositivo · cifras de nuestro propio análisis: runs, distancia y tiempo sobre el foil, velocidad máxima, mejor run, pumps, sprints lanzados · una imagen de la forma de la salida sin mapa, coordenadas ni horas" },
      { stufe: "Nivel 2", wer: "servidores que elige el rider", was: "Los runs uno a uno · el track reducido a 600 posiciones como máximo (400 como máximo por run, con velocidad), desplazado lejos si el lugar está oculto · frecuencia cardíaca por punto solo con un permiso aparte" },
      { stufe: "Nunca", wer: "", was: "Aceleración y otros datos brutos de sensores · el archivo FIT original · la grabación GPS a resolución completa · nada para publicidad, venta de datos o entrenamiento de IA" },
    ],
    p2: "La lista exacta de campos, con el código que la aplica, es pública: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Hasta que Garmin decida",
    li: [
      "Las actividades de **Garmin Connect** se quedan en pumpfoil.org (y en nuestro propio servidor de reserva, mismo operador). No van a servidores de otros operadores.",
      "Si **nuestra propia app** también grabó la misma salida, la red recibe en su lugar los resultados de esa grabación — calculados y actualizados junto a la versión de Garmin.",
      "Las **clasificaciones y récords locales** de pumpfoil.org usan la mejor grabación, como hasta ahora.",
      "El **Performance Board de la red** y los **eventos globales** usan solo la versión que se puede compartir — así cada servidor muestra las mismas cifras.",
      "Los **archivos FIT que subes tú mismo** son tus propios archivos: participan como cualquier otra grabación.",
    ],
  },
  umschalter: {
    h: "El selector en los detalles de la sesión",
    p: "Si una salida existe en las dos versiones y estas difieren, la página de la sesión muestra **Fuente de datos: Garmin Connect / app Pumpfoil**. Aquí cuenta la mejor grabación; en la red, la de la app. El selector muestra ambas, para que nadie se pregunte por qué las cifras son algo distintas en otro sitio.",
    beispiel: "Ejemplo de diciembre de 2026: archivo de Garmin 14 runs, grabación de la app 13 runs — misma salida, mismo rider.",
  },
  garmin: {
    h: "Qué le pedimos a Garmin",
    p: "Pedimos por escrito dos cosas a Garmin: la aprobación para incluir las actividades de Garmin Connect en el intercambio, con el consentimiento del rider, la mención de la fuente y el borrado en toda la red — y la confirmación de que las grabaciones de nuestra propia app se pueden compartir con consentimiento. Cuando llegue la respuesta, un único interruptor en el servidor cambiará las reglas; no hace falta ninguna actualización de la app.",
  },
  hinweis: "No es asesoramiento jurídico — es nuestra lectura de los contratos. Cada cláusula está citada con su número de sección en [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Reloj Garmin", app: "App Pumpfoil", appUnter: "Connect IQ · sube directamente", gc: "Garmin Connect",
    gcUnter: "archivo de actividad de Garmin", server: "pumpfoil.org", netz: "Red", teilt: "compartido con consentimiento",
    bleibt: "se queda hasta que Garmin decida", eigene: "si la app también la grabó: esa versión",
    cap: "La misma salida puede llegar a pumpfoil.org por dos caminos. Las grabaciones de nuestra app de Connect IQ participan en la red con el consentimiento del rider. Las actividades de Garmin Connect se quedan en pumpfoil.org hasta que Garmin decida — si nuestra app grabó la misma salida, la red recibe esa versión en su lugar.",
  },
};
export default t;
