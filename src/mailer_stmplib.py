import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


def parse_email_list(addresses: str):
    return [email.strip() for email in addresses.split(",")]


def send_auth_email_smtplib(
    smtp_server: str,
    use_ssl: bool,
    port: int,
    timeout: int,
    login: str,
    password: str,
    from_email: str,
    to_list: str,
    subject: str,
    message: str,
    ca_file: str | None = None,
) -> dict:
    
    log = {}

    # Construção das listas
    to = parse_email_list(to_list)

    # MIME email construction
    email = MIMEMultipart()
    email["From"] = from_email
    email["To"] = ", ".join(to)
    email["Subject"] = subject
    email.attach(MIMEText(message, "html"))

    context = ssl.create_default_context()
    if ca_file:
        context.load_verify_locations(cafile=ca_file)

    try:
        if use_ssl:
            server = smtplib.SMTP_SSL(smtp_server, port, timeout=timeout, context=context)
        else:
            server = smtplib.SMTP(smtp_server, port, timeout=timeout)
            server.starttls(context=context)

        server.login(login, password)
        server.sendmail(from_email, to, email.as_string())
        server.quit()

        log["status"] = "Email enviado com sucesso"
        return log

    except Exception as e:
        log["status"] = "Erro no envio"
        log["error"] = str(e)
        return log
