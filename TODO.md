# TODO

## Social Media Report y valor de impacto

- [ ] Estimar cuántas visualizaciones o interacciones puede generar un reel y traducirlas a *earned media value* (valor monetario estimado del impacto).
- [ ] Incluir una predicción o pronóstico de visualizaciones e interacciones en el Social Media Report, indicando los supuestos y la incertidumbre de la estimación.
- [ ] Mostrar el punto de equilibrio del impacto: cuántas visualizaciones o interacciones, o cuántas acciones del creador, equivaldrían a la inversión para cubrir la cuota o el costo de un reel. No presentar esto como un pronóstico de ventas ni como ROI financiero comprobado.

## Perfiles y categorías

- [ ] Incorporar perfiles de ejemplo para las categorías ejercicio, consumo, otakus y carros.
- [ ] Revisar o agregar la categoría off-road / aventura.

## Datos demográficos

- [ ] Explorar datos demográficos aproximados de la audiencia. Definir fuentes, método y límites de precisión antes de mostrarlos como estimaciones.

## Login con código (OTP)

- [ ] Permitir iniciar sesión con un código de 6 dígitos enviado por correo, que el usuario escribe dentro de la app, junto al login actual con correo y contraseña. Usar código y no *magic link*: en iOS la liga del correo se abre en Safari y no en la app instalada, así que la sesión no llega a la app.
- [ ] Guardar en Redis solo el hash del código, con expiración corta, un solo uso y máximo de intentos. Limitar solicitudes por correo e IP con `rate_limit`, y responder igual exista o no la cuenta.
