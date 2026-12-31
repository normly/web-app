# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""Subjects and copy of every email, per locale. Placeholders use str.format."""

from __future__ import annotations

_DE_WATCH_NOTE = (
    "Du erhältst diese Mail, weil das Regelwerk auf deiner Watchlist steht. "
    "Benachrichtigungen änderst du in deinem Konto."
)
_EN_WATCH_NOTE = (
    "You receive this email because the standard is on your watchlist. "
    "You can change notifications in your account."
)

COMMON: dict[str, dict[str, str]] = {
    "de": {
        "claim": "KI-gestütztes Wissen zu Normen und Regelwerken, offen für alle",
        "imprint": "Impressum",
        "privacy": "Datenschutz",
        "fallback_link": "Falls der Button nicht funktioniert, öffne diesen Link:",
        "personal_message": "Persönliche Nachricht:",
    },
    "en": {
        "claim": "AI-powered Norms and Standards, Open to Everyone",
        "imprint": "Imprint",
        "privacy": "Privacy Policy",
        "fallback_link": "If the button does not work, open this link:",
        "personal_message": "Personal message:",
    },
}

ROLE_LABELS: dict[str, dict[str, str]] = {
    "de": {"user": "Nutzer", "publisher": "Publisher", "administrator": "Administrator"},
    "en": {"user": "User", "publisher": "Publisher", "administrator": "Administrator"},
}

KINDS: dict[str, dict[str, dict[str, str | None]]] = {
    "de": {
        "verification": {
            "subject": "Bestätige deine E-Mail-Adresse",
            "heading": "Willkommen bei normly",
            "paragraph": "Bitte bestätige deine E-Mail-Adresse, um dein Konto zu aktivieren.",
            "button": "E-Mail bestätigen",
            "note": "Der Link ist {validity} gültig. Du hast dich nicht registriert? "
                    "Dann ignoriere diese Mail.",
        },
        "account_exists": {
            "subject": "Du hast bereits ein normly-Konto",
            "heading": "Konto bereits vorhanden",
            "paragraph": "Jemand wollte mit dieser E-Mail-Adresse ein Konto anlegen. Es gibt "
                         "aber schon eines. Melde dich an; falls du dein Passwort nicht mehr "
                         "weißt, kannst du es auf der Anmeldeseite zurücksetzen.",
            "button": "Anmelden",
            "note": "Du warst das nicht? Dann ignoriere diese Mail, an deinem Konto hat "
                    "sich nichts geändert.",
        },
        "magic_link": {
            "subject": "Dein Anmeldelink für normly",
            "heading": "Bei normly anmelden",
            "paragraph": "Klicke auf den Button, um dich anzumelden. Falls du noch kein "
                         "Konto hast, wird es dabei angelegt.",
            "button": "Anmelden",
            "note": "Der Link ist {validity} gültig und nur einmal verwendbar. Du hast ihn "
                    "nicht angefordert? Dann ignoriere diese Mail.",
        },
        "password_reset": {
            "subject": "Passwort zurücksetzen",
            "heading": "Passwort zurücksetzen",
            "paragraph": "Du hast angefordert, dein Passwort zurückzusetzen.",
            "button": "Neues Passwort festlegen",
            "note": "Der Link ist {validity} gültig. Du hast das nicht angefordert? "
                    "Dann bleibt dein Passwort unverändert.",
        },
        "email_change": {
            "subject": "Bestätige deine neue E-Mail-Adresse",
            "heading": "Neue E-Mail-Adresse bestätigen",
            "paragraph": "Bestätige, dass du künftig {new_email} für dein normly-Konto "
                         "verwenden möchtest.",
            "button": "Adresse bestätigen",
            "note": "Der Link ist {validity} gültig. Du hast das nicht angefordert? "
                    "Dann ignoriere diese Mail.",
        },
        "email_changed_notice": {
            "subject": "Die E-Mail-Adresse deines normly-Kontos wurde geändert",
            "heading": "E-Mail-Adresse geändert",
            "paragraph": "Dein normly-Konto verwendet ab jetzt {new_email}. Alle anderen "
                         "Anmeldungen wurden beendet.",
            "button": "Änderung rückgängig machen",
            "note": "Warst du das nicht? Dann setzt der Link {validity} lang diese Adresse "
                    "wieder ein und beendet alle Anmeldungen. Danach meldest du dich per "
                    "Anmeldelink oder Passwort-Reset neu an. Warst du es, ignoriere diese Mail.",
        },
        "watch_new_edition": {
            "subject": "Neue Ausgabe: {designation}",
            "heading": "Neue Ausgabe von {designation}",
            "paragraph": "Für „{title}“ auf deiner Watchlist ist eine neue Ausgabe "
                         "erschienen: {document}.",
            "button": "Regelwerk ansehen",
            "note": _DE_WATCH_NOTE,
        },
        "watch_national_adoption": {
            "subject": "Neue nationale Fassung: {designation}",
            "heading": "Neue nationale Fassung von {designation}",
            "paragraph": "Für „{title}“ auf deiner Watchlist ist eine neue nationale "
                         "Fassung erschienen: {document}.",
            "button": "Regelwerk ansehen",
            "note": _DE_WATCH_NOTE,
        },
        "watch_rights_change": {
            "subject": "Rechteänderung: {designation}",
            "heading": "Rechteänderung bei {designation}",
            "paragraph": "Die Nutzungsrechte für „{title}“ haben sich geändert.",
            "button": "Details ansehen",
            "note": _DE_WATCH_NOTE,
        },
        "watch_no_longer_available": {
            "subject": "Nicht mehr verfügbar: {designation}",
            "heading": "{designation} ist nicht mehr verfügbar",
            "paragraph": "„{title}“ ist in normly nicht mehr verfügbar.",
            "button": "Watchlist öffnen",
            "note": _DE_WATCH_NOTE,
        },
        "deletion_warning": {
            "subject": "Dein normly-Konto wird gelöscht",
            "heading": "Dein Konto wird bald gelöscht",
            "paragraph": "Dein Konto wurde nie bestätigt und lange nicht genutzt. Es wird "
                         "frühestens am {date} gelöscht, wenn du dich bis dahin nicht anmeldest.",
            "button": "Bei normly anmelden",
            "note": None,
        },
        "invitation": {
            "subject": "Einladung zu normly",
            "heading": "Du wurdest zu normly eingeladen",
            "paragraph": "Du wurdest eingeladen, normly mit der Rolle „{role}“{publisher} zu "
                         "nutzen. Mit dem Klick auf den Button nimmst du die Einladung an und "
                         "wirst angemeldet; ein bestehendes Konto mit dieser Adresse erhält "
                         "dabei die Rolle.",
            "button": "Einladung annehmen",
            "note": "Der Link ist {validity} gültig und nur einmal verwendbar. Du hast keine "
                    "Einladung erwartet? Dann ignoriere diese Mail.",
        },
        "account_blocked": {
            "subject": "Dein normly-Konto wurde gesperrt",
            "heading": "Dein Konto wurde gesperrt",
            "paragraph": "Dein normly-Konto wurde gesperrt; eine Anmeldung ist nicht mehr "
                         "möglich. Frei verfügbare Inhalte bleiben ohne Anmeldung nutzbar.",
            "button": None,
            "note": "Bei Fragen wende dich an {contact}.",
        },
        "account_removed": {
            "subject": "Dein normly-Konto wurde entfernt",
            "heading": "Dein Konto wurde entfernt",
            "paragraph": "Dein normly-Konto und die zugehörigen Daten wurden gelöscht. Frei "
                         "verfügbare Inhalte bleiben ohne Anmeldung nutzbar.",
            "button": None,
            "note": "Bei Fragen wende dich an {contact}.",
        },
    },
    "en": {
        "verification": {
            "subject": "Confirm your email address",
            "heading": "Welcome to normly",
            "paragraph": "Please confirm your email address to activate your account.",
            "button": "Confirm email",
            "note": "The link is valid for {validity}. You did not sign up? "
                    "Then ignore this email.",
        },
        "account_exists": {
            "subject": "You already have a normly account",
            "heading": "Account already exists",
            "paragraph": "Someone tried to create an account with this email address, but "
                         "one already exists. Sign in; if you no longer know your password, "
                         "you can reset it on the sign-in page.",
            "button": "Sign in",
            "note": "This was not you? Then ignore this email; nothing has changed in your "
                    "account.",
        },
        "magic_link": {
            "subject": "Your sign-in link for normly",
            "heading": "Sign in to normly",
            "paragraph": "Click the button to sign in. If you do not have an account yet, "
                         "it will be created.",
            "button": "Sign in",
            "note": "The link is valid for {validity} and can be used once. You did not "
                    "request it? Then ignore this email.",
        },
        "password_reset": {
            "subject": "Reset your password",
            "heading": "Reset your password",
            "paragraph": "You asked to reset your password.",
            "button": "Set a new password",
            "note": "The link is valid for {validity}. You did not request this? "
                    "Then your password stays unchanged.",
        },
        "email_change": {
            "subject": "Confirm your new email address",
            "heading": "Confirm your new email address",
            "paragraph": "Confirm that you want to use {new_email} for your normly account "
                         "from now on.",
            "button": "Confirm address",
            "note": "The link is valid for {validity}. You did not request this? "
                    "Then ignore this email.",
        },
        "email_changed_notice": {
            "subject": "The email address of your normly account was changed",
            "heading": "Email address changed",
            "paragraph": "Your normly account now uses {new_email}. All other sign-ins "
                         "were ended.",
            "button": "Undo the change",
            "note": "Was this not you? For {validity}, the link restores this address and "
                    "ends every sign-in. Then sign in again with a sign-in link or a password "
                    "reset. If it was you, ignore this email.",
        },
        "watch_new_edition": {
            "subject": "New edition: {designation}",
            "heading": "New edition of {designation}",
            "paragraph": "A new edition of “{title}” on your watchlist has been "
                         "published: {document}.",
            "button": "View standard",
            "note": _EN_WATCH_NOTE,
        },
        "watch_national_adoption": {
            "subject": "New national adoption: {designation}",
            "heading": "New national adoption of {designation}",
            "paragraph": "A new national adoption of “{title}” on your watchlist has been "
                         "published: {document}.",
            "button": "View standard",
            "note": _EN_WATCH_NOTE,
        },
        "watch_rights_change": {
            "subject": "Rights change: {designation}",
            "heading": "Rights change for {designation}",
            "paragraph": "The usage rights for “{title}” have changed.",
            "button": "View details",
            "note": _EN_WATCH_NOTE,
        },
        "watch_no_longer_available": {
            "subject": "No longer available: {designation}",
            "heading": "{designation} is no longer available",
            "paragraph": "“{title}” is no longer available in normly.",
            "button": "Open watchlist",
            "note": _EN_WATCH_NOTE,
        },
        "deletion_warning": {
            "subject": "Your normly account will be deleted",
            "heading": "Your account will be deleted soon",
            "paragraph": "Your account was never confirmed and has not been used for a long "
                         "time. It will be deleted on {date} at the earliest unless you sign "
                         "in before then.",
            "button": "Sign in to normly",
            "note": None,
        },
        "invitation": {
            "subject": "Invitation to normly",
            "heading": "You have been invited to normly",
            "paragraph": "You have been invited to use normly with the role “{role}”"
                         "{publisher}. Clicking the button accepts the invitation and signs "
                         "you in; an existing account with this address receives the role.",
            "button": "Accept invitation",
            "note": "The link is valid for {validity} and can be used once. You did not "
                    "expect an invitation? Then ignore this email.",
        },
        "account_blocked": {
            "subject": "Your normly account has been blocked",
            "heading": "Your account has been blocked",
            "paragraph": "Your normly account has been blocked; you can no longer sign in. "
                         "Freely available content remains usable without signing in.",
            "button": None,
            "note": "If you have questions, contact {contact}.",
        },
        "account_removed": {
            "subject": "Your normly account has been removed",
            "heading": "Your account has been removed",
            "paragraph": "Your normly account and its data have been deleted. Freely "
                         "available content remains usable without signing in.",
            "button": None,
            "note": "If you have questions, contact {contact}.",
        },
    },
}
