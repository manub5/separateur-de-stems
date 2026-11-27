# Intégration KDE et chopper

## Objectif et limites

Intégrer le séparateur au menu KDE, permettre son appel par d’autres logiciels,
traiter plusieurs fichiers en série et glisser les WAV produits vers d’autres
applications. Le thème, l’empaquetage, le moteur et le pipeline de publication
restent hors périmètre. La décision d’accepter plusieurs fichiers remplace
l’exclusion de la spec d’interface de septembre ; celle-ci reste une archive.

Le travail a lieu sur `integration-kde-chopper`, issue de `etape-1-chopper`.
Chaque étape se termine par les tests du projet, un seul commit local et un
arrêt pour validation. Aucun merge, push ou changement des autres branches.
L’agent ne lit pas le projet chopper et n’installe rien dans le vrai dossier
personnel.

## Étape 1 — Menu KDE et commande sur le PATH

### Approches

L’utilisateur a choisi un installateur lancé à la main avec reçu par élément
et restauration conditionnelle plutôt qu’une sauvegarde à restaurer à la main.
Un simple lien depuis le menu vers le `.desktop` du projet ne convient pas :
le menu doit fonctionner depuis un autre dossier et le lien historique a
conduit à modifier involontairement sa cible externe (Q-010).

### Installation et désinstallation

- Script Python dans `scripts/`, avec commandes `install` et `uninstall`. Le
  script retrouve le chemin réel du projet et vérifie l’exécutable de `.venv`.
- Le lanceur généré va dans `applications` sous `$XDG_DATA_HOME` (par défaut
  `~/.local/share`), le reçu et les sauvegardes dans un sous-dossier dédié de
  `$XDG_STATE_HOME` (par défaut `~/.local/state`). Le lien facultatif est
  `~/.local/bin/separateur-de-stems-ui`. Les destinations exactes, y compris
  celles du reçu et des sauvegardes, sont affichées avant toute écriture.
- Le lanceur pointe sur l’exécutable du `.venv`, définit le répertoire du
  projet et utilise les règles d’échappement Desktop Entry. Le fichier généré
  est distinct du lanceur local versionné. Aucune écriture de configuration
  globale ni changement automatique du `PATH`.
- Le script affiche le contenu du lanceur existant avant consentement. Si
  c’est un lien, il identifie le lien et ne modifie jamais sa cible. Si accepté,
  il préserve l’entrée originale (contenu ou cible du lien, selon le cas)
  avant de la remplacer. Une entrée étrangère du type répertoire ou fichier
  spécial est laissée en place. Le lien de commande exige un consentement
  séparé et n’écrase aucune entrée, même un lien cassé.
- Le reçu distingue les deux opérations. Refus ou fin de saisie signifie
  aucune modification pour l’élément. Une répétition ne recrée pas de
  sauvegarde pour une installation intacte. Si l’état ne correspond plus au
  reçu, laisser l’entrée intacte et signaler l’écart. En cas d’échec partiel,
  garder les informations nécessaires pour reprendre ou désinstaller les
  éléments réellement installés.
- La comparaison porte sur le type, les octets et les permissions du fichier,
  ou sur la cible brute d’un lien symbolique. Une entrée disparue est aussi
  un écart. Sérialiser les opérations du script, revérifier l’état après le
  consentement et enregistrer l’intention avant de remplacer une entrée.
- La désinstallation affiche les actions et demande l’accord séparément.
  Elle ne retire que les entrées encore conformes au reçu. Après le retrait
  du lanceur intact, elle restaure l’entrée sauvegardée, le cas échéant. Elle
  conserve les entrées modifiées et les sauvegardes nécessaires ; elle ne
  supprime pas de répertoire partagé.
- L’appel `separateur-de-stems-ui --file <fichier>` doit fonctionner depuis
  le répertoire de l’appelant : ses chemins audio relatifs sont résolus de ce
  point de vue, tandis que les modèles et caches par défaut restent rattachés
  au projet. Un dossier de modèles personnalisé relatif reste lui aussi
  interprété depuis le projet, comme via le lanceur local. Les invariants du
  moteur sont préservés.

### Validation

Faux `HOME` sous `.cache/` du projet et variables XDG isolées. Vérifier
installation neuve, consentements distincts, refus sans écriture, sauvegarde et
restauration du lanceur, lien préexistant, répétition, désinstallation partielle
et conservation des modifications ultérieures. Tester les chemins de projet avec
espaces et accents et le lancement depuis un autre dossier. Actualiser
`AGENTS.md`, `DECISIONS.md` (remplacer D-022), `README.md` dans les deux langues
et `PROGRESS.md`. Q-010 reste ouverte tant que le vrai lanceur n’a pas été
traité par l’utilisateur.

## Étape 2 — Réception d’un WAV

Tester un dépôt `text/uri-list` contenant un `QUrl` de fichier WAV local, en
vérifiant l’acceptation et la sélection du fichier réel. Ajouter un test du
point d’entrée `separateur-de-stems-ui --file` avec un WAV synthétique dont le
chemin contient des espaces et des accents ; vérifier la sélection sans
démarrer une séparation. Corriger uniquement les défauts mis en évidence.

## Étape 3 — File et instance unique

- Dépôt de plusieurs URL de fichiers locaux, sélection multiple dans
  « Ouvrir » et `--file` répétable : toutes les entrées passent par le même
  ajout à la file. Une invocation à un seul `--file` reste compatible.
- Afficher le nom et l’état traduit : en attente, en cours, terminé, échec.
  Seules les entrées en attente sont retirables. Les entrées valides d’un
  dépôt mixte sont ajoutées ; les entrées rejetées sont signalées.
- Proposition de fonctionnement : l’ajout au repos ne démarre aucun calcul ;
  « Séparer » lance la file avec les réglages du lot. Un ajout pendant un lot
  rejoint sa fin. Après un échec, la file continue. Le prochain calcul ne
  commence qu’après la fin du précédent worker. L’annulation vide les entrées
  en attente, annule le calcul actif et conserve les sorties déjà publiées.
  Chaque fichier conserve la publication atomique dans son propre dossier.
  La fermeture arrête la file puis attend le worker. Au plus une proposition
  d’ouverture du dossier est affichée en fin de lot.
- Les WAV restent accessibles depuis chaque
  morceau terminé du lot, afin de pouvoir les glisser même après le traitement
  du morceau suivant.
- Vérifier les API Qt officielles avant l’implémentation. Préférer un canal
  Qt local réservé à l’utilisateur, avec verrou de démarrage pour éviter
  deux fenêtres lors d’appels simultanés. La seconde invocation transmet des
  chemins absolus et attend un accusé de réception ; en cas d’échec elle
  signale l’erreur au lieu d’ouvrir une seconde fenêtre. Prévoir le redémarrage
  après fermeture ou arrêt brutal. L’instance est unique pour l’utilisateur
  au sein de sa session graphique. Un appel sans fichier demande de montrer
  la fenêtre ; un appel pendant la fermeture est refusé. L’accusé distingue
  les chemins ajoutés des chemins rejetés ; un délai expiré ne déclenche pas
  de renvoi automatique.
- Tester entrées multiples, ordre, retrait, échec suivi d’une réussite,
  annulation sans perte des résultats durables, appels successifs et
  simultanés. Les tests de file injectent un worker sans inférence.

## Étape 4 — Glisser un WAV publié

Ajouter une poignée par ligne de résultats avec le bouton chopper existant.
La ligne garde ensemble la piste et son chemin pour pouvoir accueillir plus
tard une couleur ou une forme d’onde. La poignée émet l’URL locale du WAV
publié avec une action de copie, sans créer de fichier temporaire. Tester la
charge utile MIME, l’action de glisser, les noms complexes et la coexistence
avec le bouton.

Validation manuelle par l’utilisateur : dans une session KDE Wayland, démarrer le séparateur en
XCB, séparer un WAV synthétique avec un nom accentué et espacé, glisser une
piste sur un emplacement audio dans Bitwig puis dans la zone de réception du
chopper. Vérifier l’import du bon WAV dans les deux applications et que
l’original reste dans son dossier de sortie. Vérifier aussi le bouton chopper.
