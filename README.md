# Radar de lavadoras Bogotá
1. Crea un repositorio público en GitHub y sube el contenido completo (incluida la carpeta oculta .github). No subas tokens.
2. En Settings > Pages selecciona GitHub Actions como fuente.
3. En Telegram abre @BotFather, /newbot, copia el token. Abre tu bot y envíale /start. Consulta https://api.telegram.org/bot<TOKEN>/getUpdates en privado y copia message.chat.id (no compartas la URL).
4. En GitHub Settings > Secrets and variables > Actions crea TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID.
5. En Actions > Monitor de precios > Run workflow ejecuta la primera consulta. El enlace del panel aparece en el job pages.
6. Edita config.json para agregar fichas individuales verificadas de tiendas y modelos. No uses páginas de búsqueda. Los umbrales están en COP.

El cron corre al minuto 17 de cada hora; GitHub puede retrasarlo o desactivarlo tras inactividad. Repositorios públicos tienen runners estándar gratuitos sujetos a condiciones de GitHub. El histórico público no contiene secretos. No uses un repositorio público si deseas ocultar tus preferencias de compra.

El extractor genérico lee Product/Offer JSON-LD. No evade bloqueos ni CAPTCHA. No se han validado las páginas en vivo. Solo se alerta cuando la oferta declara COP, referencia exacta, NewCondition, InStock y región de entrega Bogotá. Esto puede dejar todas las tiendas pendientes: muchas requieren seleccionar ciudad en carrito o usan datos dinámicos. No se garantiza precio final, garantía, vendedor, instalación ni inventario real. Se requiere adaptar cada tienda si no expone esos datos. Los precios pendientes aparecen separados en el panel. No se inventa disponibilidad. Los modelos Samsung están configurados como objetivos pero necesitan URLs individuales; solo se incluyen dos URLs LG conocidas de la conversación. El histórico empieza vacío. Retención máxima 30.000 observaciones. Telegram repite una oferta tras 24 horas o si baja respecto a la última alerta. Respeta condiciones de cada tienda y agrega fuentes solo si permiten consulta automatizada.
