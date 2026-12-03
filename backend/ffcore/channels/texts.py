"""What the platform itself says inside a chat channel (15-2), in the channel's language.

The console's texts live in frontend/messages; these few lines are written by the backend into
Mattermost (15-2), Slack and Teams (15-3). A channel's `config.locale` is `en` (the product
default) or `tr`; both catalogues have the same keys (unit test).
"""

LOCALES = ("en", "tr")
DEFAULT_LOCALE = "en"

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "sources": "Sources",
        "tools": "Tools used",
        "page": "p.",
        "preparing": "Preparing your answer…",
        "approval_title": "Approval needed: {action}",
        "approval_assignee": "Can be decided by: {role} (with edit access)",
        "approve": "Approve",
        "reject": "Reject",
        "approval_note": "To add a note, decide in the console.",
        "approved_by": "Approved by {user}.",
        "rejected_by": "Rejected by {user}.",
        "question": "The assistant asks: {question}",
        "error": "The answer could not be completed ({code}).",
        "no_account": "You have no account on the platform; ask your administrator.",
        "not_member": "You are not a member of this assistant's project.",
        "email_hidden": "Your e-mail address is not visible to the assistant, so you cannot be "
        "matched to a platform account; ask your administrator.",
        "identity_unverifiable": "Your Mattermost account signs in with an e-mail address and "
        "password, so the assistant cannot be sure the address is yours; ask your administrator.",
        "identity_unverifiable_slack": "The assistant answers only members of this workspace "
        "whose e-mail address Slack has confirmed (no guests or people from other organisations); "
        "ask your administrator.",
        "identity_unverifiable_teams": "The assistant answers only users of this organisation's "
        "Microsoft tenant; ask your administrator.",
        "forbidden": "You are not allowed to decide this approval ({code}).",
        "approval_gone": "This approval is no longer open ({code}).",
        "rate_limited": "Too many messages right now; try again in a minute.",
        "unavailable": "The assistant is not available right now ({code}).",
    },
    "tr": {
        "sources": "Kaynaklar",
        "tools": "Kullanılan araçlar",
        "page": "s.",
        "preparing": "Cevabınız hazırlanıyor…",
        "approval_title": "Onay gerekiyor: {action}",
        "approval_assignee": "Karar verebilen: {role} (düzenleme erişimiyle)",
        "approve": "Onayla",
        "reject": "Reddet",
        "approval_note": "Not eklemek için konsolda karar verin.",
        "approved_by": "{user} onayladı.",
        "rejected_by": "{user} reddetti.",
        "question": "Asistan soruyor: {question}",
        "error": "Cevap tamamlanamadı ({code}).",
        "no_account": "Platformda hesabınız yok; yöneticinize başvurun.",
        "not_member": "Bu asistanın projesinin üyesi değilsiniz.",
        "email_hidden": "E-posta adresiniz asistana görünmüyor, bu yüzden platform hesabıyla "
        "eşlenemiyorsunuz; yöneticinize başvurun.",
        "identity_unverifiable": "Mattermost hesabınız e-posta ve parolayla giriyor; asistan "
        "adresin size ait olduğundan emin olamıyor. Yöneticinize başvurun.",
        "identity_unverifiable_slack": "Asistan yalnız bu çalışma alanının, e-posta adresi Slack "
        "tarafından doğrulanmış üyelerine cevap verir (misafirler ve başka kurumlardan kişiler "
        "değil); yöneticinize başvurun.",
        "identity_unverifiable_teams": "Asistan yalnız bu kurumun Microsoft kiracısındaki "
        "kullanıcılara cevap verir; yöneticinize başvurun.",
        "forbidden": "Bu onaya karar verme yetkiniz yok ({code}).",
        "approval_gone": "Bu onay artık açık değil ({code}).",
        "rate_limited": "Şu an çok fazla mesaj var; bir dakika sonra yeniden deneyin.",
        "unavailable": "Asistan şu an kullanılamıyor ({code}).",
    },
}


def text(locale: str, key: str, **values: str) -> str:
    catalogue = TEXTS.get(locale)
    if catalogue is None:
        raise ValueError(f"channel_locale_unknown: {locale}")
    return catalogue[key].format(**values) if values else catalogue[key]
