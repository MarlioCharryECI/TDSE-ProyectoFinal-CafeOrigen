# Guion del video: Sello Origen

Marlio Charry · Variación A · Confianza · Duración objetivo: 3:40 (máximo 4:00)

Cada bloque dice qué se ve en pantalla y qué se dice. Es texto para hablar, no para leer: frases cortas,
preguntas y pausas. Lo que va en **negrita** se dice con énfasis; `(pausa)` es un silencio de un segundo.
Si una frase no te suena tuya, cámbiala: lo que importa es que se oiga natural.

## Cómo usar la voz

- **Arranque con sonrisa.** Los primeros 10 segundos marcan el tono; dilo como si se lo contaras a alguien.
- **Hallazgo despacio.** Es la parte de la historia: baja el ritmo y deja que la pregunta quede sonando.
- **Demo con energía.** Narra lo que pasa mientras pasa ("ejecuto… y miren"). No leas el JSON: señala el resultado.
- **Cierre firme.** Última frase lenta y en tono descendente.

## Antes de grabar (5 minutos)

1. Cierra notificaciones (Windows: Configuración → Sistema → Notificaciones → No molestar).
2. Desde la raíz del repositorio, en PowerShell:
   ```powershell
   powershell -ExecutionPolicy Bypass -File docs\demo\preparar_grabacion.ps1
   ```
   Abre el servidor en otra ventana (limpio, sin datos de tomas anteriores), GitHub y Swagger (`/docs`).
3. En la terminal que vas a grabar:
   ```powershell
   $env:PYTHONIOENCODING='utf-8'; Set-ExecutionPolicy -Scope Process Bypass; .\.venv\Scripts\Activate.ps1; cls
   ```
4. Letra de la terminal en 16–18 pt (Ctrl + rueda del ratón) y zoom del navegador en 125 %.
5. En Swagger, despliega `POST /v1/decisiones` y pulsa **Try it out**. Ten abiertos en un editor
   `docs/demo/compra_10_marzo.json`, `compra_20_marzo.json` y `aprobacion.json` para copiar y pegar.
6. Graba con la herramienta Recortes (**Win + Shift + R**, activa el micrófono) u OBS. No uses Win + Alt + R:
   graba una sola ventana y aquí cambias entre terminal y navegador.
7. Ensaya una vez con cronómetro. Si te pasas de 4:00, quita primero lo marcado *[se puede quitar]*; nunca la demo.

> Si repites la toma, vuelve a correr el paso 2: reinicia el servidor y las métricas quedan en cero.

---

## 0:00–0:12 · Identificación

**Pantalla:** diapositiva 1 (portada, con tu nombre y la variación). La presentación está en
https://claude.ai/artifact/GeD6rFeAPxbucvebofZ7Qx, en modo Presentar.

> ¡Hola! Soy **Marlio Charry**, y este es mi proyecto final de Transformación Digital, **variación A:
> Confianza**. Les presento **Sello Origen**.

## 0:12–0:45 · Hallazgo decisivo (2 puntos)

**Pantalla:** diapositiva 2 (clic para que aparezca la respuesta) y luego diapositiva 3 (clic en "¿Cuál manda?").

> Arranquemos con una pregunta. Si Café Origen estrena una app nueva y un chatbot… **¿qué sigue roto?**
> (pausa) Algo muy básico: la empresa **no puede demostrar qué le debe a un cliente**.
>
> Miren este caso. Es **20 de marzo**. Un cliente que no está activo en el programa compra dos bebidas
> calientes. Según POL-01… **tiene descuento**. Según POL-02… **no**. ¿Y cuál manda? (pausa) **Nadie sabe.**
> Ningún registro lo dice. Y un chatbot aquí habría contestado con toda seguridad… cualquiera de las dos.

## 0:45–1:15 · Idea diferenciada (2 puntos)

**Pantalla:** diapositiva 4. En 1:15 pasa a la 5.

> Por eso mi idea no es automatizar mejor. Es **automatizar la duda**.
>
> Sello Origen tiene tres piezas. **Uno:** un registro único de políticas, con dueño, y un linter que avisa
> cuando dos versiones se pisan. **Dos:** un motor con tres respuestas: acepta, rechaza… o
> **indeterminado**. Cuando la política no deja decidir, el sistema **no adivina**: se lo pasa a una persona
> y le avisa al dueño de la política. **Tres:** una promesa firmada que la caja verifica **aunque no tenga
> internet**. Y una regla de oro: **ni un peso** de compensación sale sin que lo apruebe un humano.

## 1:15–1:35 · Alternativa rechazada y decisión (1 punto)

> ¿Y el asistente que resuelve casos solo, el que pidió comercial? **Lo descarté.** No hay consentimiento
> para decisiones automáticas sobre compensaciones. Sí, pierdo velocidad en el piloto. Pero gano algo que hoy
> no existe: **poder demostrar qué se decidió y por qué**. Y cabe en el presupuesto: Beta más una capa propia,
> 1.161,5 millones con reserva, **38,5 por debajo del techo**.

## 1:35–2:55 · Demostración en vivo (3 puntos)

**Pantalla:** diapositiva 6 ("En vivo") mientras dices la frase; luego Alt + Tab a la terminal.

> Bueno, **basta de hablar. Vamos al código, en vivo.**

**Pantalla: terminal.** Ejecuta `python -m pytest -v`.

> Primero, las pruebas… (espera "28 passed") **veintiocho de veintiocho**, en verde.

**Pantalla: Swagger, `POST /v1/decisiones` → Try it out.** Pega `compra_10_marzo.json` → **Execute**.

> Mando una compra del **10 de marzo**: capuchino y americano en la tienda T01. Ejecuto… y **ACEPTA**. Regla
> POL-01, versión 1, 1.200 pesos de descuento. Y fíjense: **me explica por qué**, en español claro.

Pega `compra_20_marzo.json` → **Execute**.

> Ahora, **exactamente la misma compra**. Solo cambio la fecha: **20 de marzo**. Ejecuto… (pausa)
> **INDETERMINADO**. Me dice: "según POL-01 aplica, según POL-02 no, y nadie definió cuál prevalece".
> **No adivina.** Y miren la compensación de 15.000 pesos: **pendiente de aprobación humana**. Ejecutada:
> **falso**.

*[se puede quitar]* Abre `POST /v1/decisiones/{decision_id}/compensacion/aprobacion` con el `decision_id`
de la respuesta, pega `aprobacion.json` sin la cabecera `X-Rol` → **Execute**.

> ¿Y si el cajero intenta aprobarla él mismo? **403.** No tiene el rol.

**Pantalla: terminal.** Ejecuta `python demo.py --pausa`. Deténte en los casos 2, 4 y 7; en los demás, Enter
sin hablar.

> Ahora, rápido, tres casos más. Una solicitud mal hecha: tienda que no existe, fecha inventada, sin
> productos. **422**, campo por campo, y **no se crea nada**. (caso 4) El linter **encontró por sí mismo** el
> choque: POL-01 y POL-02 se pisan del 15 al 31 de marzo. (caso 7) Y el último: alguien **altera el QR**…
> **firma inválida**. La caja no se deja.

## 2:55–3:15 · Qué me haría cambiar de opinión (1 punto)

**Pantalla:** Alt + Tab de vuelta a la presentación, diapositiva 7. Luego la 8 (IA) y la 9 (cierre).

> ¿Qué me haría cambiar de opinión? Lo primero del piloto es revisar **las 120 reclamaciones**. Si la mayoría
> resultan decisiones claras pero **mal tomadas**, y no indeterminadas, me equivoqué de foco y toca probar el
> motor. *[se puede quitar]* Y si el canje doble sin conexión se vuelve un problema real, paso al plan B:
> publicar una regla solo cuando cada tienda confirme que la recibió.

## 3:15–3:35 · Uso de IA (1 punto)

> Sobre la IA: trabajé con **Claude y Claude Code** para resumir el expediente, comparar alternativas,
> generar el código y verificar las cuentas. Me quedé con la idea del **indeterminado**. Y rechacé una frase
> que decía que en el piloto "no había respuesta correcta": era más de lo que la evidencia aguantaba, así que
> la dejé como **hipótesis**. Y las pruebas ya las vieron: **corren en mi equipo**.

## 3:35 · Cierre

> Sello Origen. (pausa) **Antes de automatizar… demostrar.** Gracias.

---

## Después de grabar

- Mira el video completo: que se oiga el audio, que se lea la terminal y que se vean las respuestas.
- Duración entre 2:00 y 4:00. Formato MP4.
- Si pesa más de 25 MB: súbelo a Drive con permiso "Cualquier persona con el enlace" y ábrelo en una ventana
  de incógnito antes de mandar el correo.
