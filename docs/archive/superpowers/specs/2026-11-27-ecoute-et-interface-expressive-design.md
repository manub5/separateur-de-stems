# Écoute des pistes et interface Material 3 Expressive

## Pistes et échanges

- Utiliser la même petite poignée à six points à côté du titre de l’original
  en haut et de chaque piste séparée. Une infobulle et un nom accessible
  expliquent le geste ; aucun libellé « Glisser le WAV » n’occupe la ligne.
- Retirer le bouton d’envoi direct au chopper de l’interface. Conserver son
  implémentation dans le code, sans bouton, menu ni autre déclencheur actif.
  L’export WAV et MP3 reste inchangé. Le dépôt passe par la poignée : une URL
  locale du fichier original ou du WAV publié, en copie, sans transcodage ni
  fichier temporaire. L’import manuel reste possible depuis le dossier de
  sortie. Le contrat entrant
  `separateur-de-stems-ui --file <fichier>` reste inchangé.
- La poignée est préférable à un menu de destination : c’est le geste de
  dépôt qui choisit Bitwig, le chopper ou une autre application. L’original
  affiché en haut suit le morceau sélectionné dans la liste.

## Écoute

- Le clic sur le titre ou sur la petite icône lecture/pause commande le même
  lecteur, pour l’original et les pistes séparées. Un seul fichier joue à la
  fois ; changer de piste remplace la source et commence au début. Un second
  clic sur la piste en cours la met en pause ; un nouveau clic reprend l’écoute.
- Préférer le lecteur multimédia Qt intégré à un lecteur externe : il permet
  de conserver l’état lecture/pause dans la fenêtre. Vérifier les API et
  signaler les fichiers absents et formats non lus par le backend Linux.
  Aucun changement du moteur de séparation ou des fichiers publiés.

## Réglages et apparence

- Les réglages proposent le même dossier de sortie que la fenêtre principale,
  avec sélecteur de dossier et persistance. Valider applique le choix ;
  annuler conserve la valeur. Les réglages d’un lot actif restent figés.
- L’anglais est utilisé en l’absence de choix enregistré. Les préférences
  explicites, y compris « système », restent respectées.
- Thème sombre inspiré de Material 3 Expressive, en QSS sous
  `separateur_de_stems/ui/`. Palette proposée : fond `#12151C`, surface
  `#1D2430`, surface active `#293347`, texte `#EDF1FA`, accent
  `#ABC7FF`, contour `#8793A9`. Garder un accent distinct par type de piste
  en complément du texte. Titre de l’original plus marqué, lignes compactes
  et alignées, formes arrondies pour les actions importantes et focus visible.
  Typographie : police sans-serif du bureau, avec des poids distincts pour
  l’original et les résultats. Pas de forme d’onde ajoutée par ce chantier.

## Validation

Tester la lecture/pause et le passage d’une source à l’autre, les URL de
glisser pour l’original et les résultats (accents, espaces et piste d’un
morceau précédent), les réglages et l’anglais par défaut. Vérifier la suite
hors écran, le test synthétique de bout en bout et les hooks avant tout commit
local. L’écoute réelle et le dépôt dans Bitwig et le chopper sous KDE Wayland
avec le séparateur en XCB restent des essais graphiques.
