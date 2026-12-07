# Seguridad

## Informar de un problema

Si encuentras una vulnerabilidad, **no abras un issue público**. Usa la opción
**Security → Report a vulnerability** de este repositorio, con una descripción y los pasos
para reproducirla. El aviso solo lo ve el autor.

## Buenas prácticas al desplegar

- Nunca subas tu `.env`. Ya está en `.gitignore`.
- Si un token se filtra, regénéralo de inmediato en el Developer Portal (**Bot → Reset Token**)
  y revoca la clave de Groq en su consola.
- Da al bot solo los permisos que necesita y coloca su rol justo por encima de los roles que gestiona.
- `/owner` solo responde al `OWNER_ID` configurado.
