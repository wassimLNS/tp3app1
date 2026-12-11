# Guide d’utilisation de CryptHealth

La consigne la plus récente remplace le précédent modèle KMS du rapport : **seuls le médecin et le patient conservent les clés cliniques**. Seul le médecin crée et chiffre les dossiers ; les deux peuvent les déchiffrer sur leur appareil. Le serveur reçoit uniquement le contenu chiffré et les métadonnées autorisées.

## 1. Démarrer l’application

Avec Python 3.11 ou plus récent, dans PowerShell ouvert dans le dossier du projet :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Ouvrez **http://127.0.0.1:5000** et gardez le terminal ouvert. Pour arrêter, utilisez **Ctrl+C**. Aux démarrages suivants, seule la dernière commande est nécessaire. Hors de localhost, HTTPS est nécessaire pour Web Crypto.

## 2. Comptes de démonstration

Mot de passe commun : **`CryptHealth!2026`**.

- Médecin Sara : `sara@crypthealth.demo`.
- Médecin Yacine : `yacine@crypthealth.demo`.
- Médecin Lina : `lina@crypthealth.demo`.
- Patiente Amina : `amina@crypthealth.demo`, identifiant **`patient-001`**.
- Directeur : `hospital@crypthealth.demo`.
- Wilaya : `wilaya@crypthealth.demo`.
- Ministère : `ministry@crypthealth.demo`.

Les boutons **Doctor**, **Patient** et **Ministry** ouvrent les comptes principaux. **Sign out**, en haut à droite, permet de changer de compte. Une nouvelle base contient 18 profils fictifs et leurs relations de soins, mais aucun dossier préchiffré : sa création nécessite une clé détenue par le médecin.

## 3. Préparer les clés avec Sara

1. Ouvrez **My clinical keys**.
2. Cliquez sur **Generate doctor secret**.
3. Conservez la valeur de 64 caractères hexadécimaux dans un emplacement privé, hors de l’application, avant de fermer la fenêtre.
4. Dans **Give a patient their key**, choisissez Amina et saisissez votre secret médecin.
5. Cliquez sur **Derive patient key locally**.
6. Transmettez la clé affichée uniquement à Amina, par un canal privé. Ne lui transmettez pas votre secret médecin.

Le même secret médecin retrouve toujours la même clé pour le même patient. Un autre médecin obtient une autre clé. Le patient doit conserver séparément les clés fournies par ses différents médecins.

**Le mot de passe de connexion n’est pas une clé de chiffrement.** Le serveur ne peut ni retrouver ni réinitialiser les clés cliniques. L’application ne les sauvegarde pas dans la base ou dans le stockage du navigateur. Les champs de clé sont effacés après utilisation. La perte de toutes les copies utilisables peut rendre les dossiers illisibles.

## 4. Créer et ouvrir un dossier

Avec Sara :

1. Cliquez sur **New medical record**.
2. Choisissez Amina et saisissez votre **Doctor secret**.
3. Choisissez le code de maladie et l’état, puis remplissez **Diagnosis**, **Treatment** et éventuellement **Notes** avec des informations fictives.
4. Cliquez sur **Encrypt & save record**.
5. Le navigateur chiffre les données. L’API reçoit le texte chiffré, les index et l’identifiant préparé ; elle ne reçoit pas votre clé, le diagnostic ou le traitement en clair.
6. Cliquez sur **Open record**, saisissez votre secret médecin et cliquez sur **Decrypt locally**.
7. **Integrity verified on your device** indique que votre navigateur a vérifié le dossier avant affichage.

Si une clé différente est saisie pour un patient ayant déjà un dossier v3, le navigateur vérifie un ancien dossier avant d’enregistrer le nouveau. Un échec peut indiquer une mauvaise clé ou un dossier altéré. Plusieurs dossiers le même jour sont possibles ; les doublons de soumission sont traités sans créer de copie supplémentaire.

## 5. Ouvrir le dossier avec Amina

1. Déconnectez Sara et connectez Amina.
2. Ouvrez **My records**, puis **Open record**.
3. Saisissez la **clé patient fournie par Sara**, puis **Decrypt locally**.
4. Le contenu est déchiffré uniquement dans votre navigateur.

Amina ne peut pas créer ni envoyer de dossier. Elle n’a pas accès au laboratoire ou aux comptes d’autres patients. Une clé provenant de Yacine ne déchiffre pas les dossiers de Sara.

AES étant symétrique, une personne possédant une clé peut techniquement chiffrer des octets hors de l’application. Le droit de créer un dossier dans CryptHealth reste réservé au médecin, contrôlé par l’API authentifiée.

## 6. Ajouter ou rattacher un patient

Avec un médecin, ouvrez **Patients** :

- **Add patient** crée un compte avec un mot de passe initial d’au moins 12 caractères. Conservez les identifiants du compte de test pour tester ensuite son espace.
- **Link existing** réutilise un profil existant avec son identifiant, par exemple `patient-001`. Ce rattachement ne donne pas accès aux dossiers des autres médecins.
- **View patient** montre le profil et vos dossiers ; **My profile** montre l’identifiant du compte connecté.

Il n’y a pas d’envoi automatique d’e-mail ni de récupération de mot de passe. La vérification des professionnels et le consentement patient restent à prévoir pour une véritable mise en service.

## 7. Responsables et statistiques

Les comptes hôpital, Wilaya et ministère n’ont aucune clé clinique et ne peuvent pas ouvrir les dossiers. Leur périmètre couvre respectivement leur hôpital, leur Wilaya ou l’ensemble de la démonstration.

**Health analytics** publie un comptage du total des patients distincts représentés dans les dossiers du périmètre. Choisissez ε, puis **Release protected count**. Le mécanisme ajoute un bruit de Laplace : le symbole ≈ indique un résultat approximatif.

Le budget initial de **5 ε** est partagé entre tous les comptes organisationnels. Une requête identique pour le même état des données réutilise sa réponse sans dépense supplémentaire ; après changement du jeu de dossiers, une nouvelle réponse peut consommer du budget. Les nouvelles publications sont refusées si le budget est épuisé.

Les statistiques cliniques par maladie et le filtre serveur par code sont désactivés : les index sont propres à chaque paire médecin–patient et le serveur ne possède plus de secret national permettant de comparer les catégories. Les anciennes publications restent visibles comme résultats historiques.

**Security & keys** présente le journal d’activité et les règles d’accès. La rotation de clés par le ministère est supprimée. Le journal indique la récupération du contenu chiffré ; le serveur ne peut pas attester qu’un utilisateur l’a effectivement déchiffré sur son appareil.

## 8. Laboratoire de recherche

**Research lab**, accessible aux médecins et responsables, utilise des données synthétiques indépendantes des dossiers cliniques :

- **Synthetic data** : choisir le volume, la graine et les distributions, puis **Generate dataset**. **Download Parquet** exporte les données synthétiques en clair ; **Export results** exporte les mesures.
- **Algorithm benchmarks** : **Run benchmarks** mesure les performances sur votre ordinateur. AES-CTR et CBC sont des comparaisons sans authentification ; les dossiers utilisent AES-GCM.
- **Security experiments** : **Run experiments** illustre altération, répétition, fréquences d’index, collisions sur de petits nonces pédagogiques et bruit de confidentialité.

Le navigateur limite la génération à 100 000 enregistrements. Les scripts `simulate.py`, `bench.py`, `attacks.py` et `integrity.py` permettent des expériences depuis le terminal. Le README documente Spark facultatif avec Java 21 et PySpark. Les mesures ne sont pas des prévisions de performances sur un cluster réel.

## 9. Ancienne installation et dépannage

Les dossiers de l’ancienne version KMS sont conservés sans modification. Leur ouverture affiche une demande de migration : le nouveau serveur ne possède pas de chemin de déchiffrement pour ces dossiers. Leur conversion nécessite une procédure explicite avec leurs propriétaires et de nouvelles clés. Pour tester immédiatement, créez un nouveau dossier avec votre secret médecin.

Les anciens fichiers de clé et lignes de zones peuvent encore être présents sur l’ordinateur pour conserver la possibilité de récupération. Le nouveau serveur ne les charge pas. Ne les supprimez pas sans organiser la récupération des anciens dossiers ; ne les réutilisez pas pour les nouveaux dossiers.

Si la page ne s’ouvre pas, vérifiez que le terminal affiche `Running on http://127.0.0.1:5000`. Si un module manque, réinstallez `requirements.txt` avec le même Python que celui utilisé pour démarrer. Une session expirée nécessite une reconnexion ; après trop de tentatives de connexion, attendez une minute.

En cas d’échec de déchiffrement, vérifiez le bon secret médecin ou la clé du bon médecin côté patient. Une altération du dossier produit également un échec. Aucune récupération serveur n’est proposée.

## 10. Dépôt et limites

Le dépôt `wassimLNS/tp3app1` contient le code, le guide, les documents sources, les tests et les résultats de recherche, sans `.gitignore` à la demande du propriétaire. La base locale et l’ancienne clé racine ont été exclues de la publication. Vérifiez les fichiers sélectionnés avant un nouvel envoi ; les clés privées conservées personnellement ne doivent jamais être publiées.

Ce prototype doit être utilisé avec des données fictives. Le navigateur et le code qu’il exécute doivent être de confiance : un appareil ou un code client compromis peut capturer les clés. Une utilisation réelle nécessite HTTPS, un contrôle de distribution du client, un parcours de consentement, une gestion des identités et une revue de sécurité.
