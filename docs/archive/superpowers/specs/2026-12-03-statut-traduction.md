# Retraduction du statut de séparation

Quand l’utilisateur change de langue dans les réglages, le statut courant
doit suivre les menus et boutons immédiatement, dans les deux sens FR/EN.
Les résultats, la progression et le journal restent intacts ; les détails
techniques reçus du moteur ou de Qt sont conservés tels quels.

Conserver de quoi recalculer le libellé Qt courant permet de garder le
contexte et les paramètres du message. Effacer le statut ferait perdre
l’information ; traduire à partir du texte affiché serait ambigu.
