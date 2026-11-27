# Envoyer une piste au chopper

Après une séparation réussie, afficher sous la progression le nom de chaque
WAV publié et un bouton « Envoyer au chopper » / « Send to chopper ». Le
journal, les sorties MP3 et le dialogue du dossier de sortie restent inchangés.
Les lignes correspondent à la dernière séparation réussie et sont remplacées
au prochain succès. Les boutons suivent le changement de langue à chaud.

## Approches

L’affichage de lignes de résultats a été validé : il rend le bouton visible
pour chaque piste, contrairement à un menu contextuel du journal. Le lancement
via `QProcess.startDetached` est demandé : il n’attend pas la fin de l’outil,
contrairement à un appel synchrone, et ne passe pas par un shell.

## Contrat

Le seul lien est `chopper <fichier.wav>`. Rechercher `chopper` dans le `PATH`
au clic, passer le WAV absolu comme seul argument et signaler dans l’interface
les trois échecs : commande absente, fichier disparu, lancement impossible.
Aucun code ni dépendance du chopper n’est ajouté. Pas de changement de thème.
Tests Linux sans écran, signal synthétique, un commit local puis arrêt.
