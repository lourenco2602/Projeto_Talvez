import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


def parse_email_list(addresses: str | None):
    if not addresses:
        return []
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
    cc_list: str | None,
    bcc_list: str | None,
    subject: str,
    message: str,
    show_protocol: bool = False,
    ca_file: str | None = None,
) -> dict:
    
    log = {}

    # Construção das listas
    to = parse_email_list(to_list)
    cc = parse_email_list(cc_list)
    bcc = parse_email_list(bcc_list)
    all_receivers = to + cc + bcc

    # MIME email construction
    email = MIMEMultipart()
    email["From"] = from_email
    email["To"] = ", ".join(to)
    if cc: email["Cc"] = ", ".join(cc)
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

        if show_protocol: print("[SMTP] Connected")

        server.login(login, password)
        server.sendmail(from_email, all_receivers, email.as_string())
        server.quit()

        log["status"] = "Email enviado com sucesso"
        log["to"] = to
        log["cc"] = cc
        log["bcc"] = bcc
        return log

    except Exception as e:
        log["status"] = "Erro no envio"
        log["error"] = str(e)
        return log
