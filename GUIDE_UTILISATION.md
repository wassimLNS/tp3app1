# Guide d’utilisation de CryptHealth

Ce guide explique comment installer, lancer et tester l’application, puis utiliser chaque espace. Les intitulés des boutons sont conservés en anglais pour correspondre à l’interface.

CryptHealth est un **prototype universitaire local** : tous les patients de démonstration sont fictifs. Utilisez uniquement des données de test. En cas de contradiction entre les documents de conception, **`report (2).pdf` est prioritaire** ; les choix effectivement réalisés sont détaillés dans le `README.md`.

## 1. Installer et démarrer

### Prérequis

- Python 3.11 ou plus récent ; le projet a été testé avec Python 3.14.
- Un navigateur récent : Chrome, Edge ou Firefox, par exemple.
- Une connexion Internet pour télécharger les dépendances lors de l’installation. Ensuite, les fonctions principales s’exécutent localement.

Node.js n’est pas nécessaire pour utiliser l’application. Java et PySpark ne sont nécessaires que pour l’expérience Spark facultative.

### Première installation sous Windows

Ouvrez PowerShell dans le dossier du projet et exécutez :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Cette méthode garde les dépendances du projet dans un environnement séparé et ne nécessite pas d’activer de script PowerShell.

Ouvrez ensuite cette adresse dans votre navigateur :

**http://127.0.0.1:5000**

Gardez le terminal ouvert pendant l’utilisation. Pour arrêter le serveur, revenez dans ce terminal et appuyez sur **Ctrl+C**.

### Démarrages suivants

Depuis le même dossier :

```powershell
.\.venv\Scripts\python.exe app.py
```

Si les dépendances sont déjà installées dans votre Python habituel, `python app.py` fonctionne aussi. Le lanceur `start.ps1` utilise ce Python habituel.

Au premier démarrage, l’application crée son dossier local `instance/`, sa base de données et ses clés de développement. Les comptes de démonstration sont créés automatiquement si la base ne contient encore aucun compte.

## 2. Se connecter pour tester

Sur la page d’accueil, les boutons **Doctor**, **Patient** et **Ministry** ouvrent directement les principaux comptes de démonstration. Pour tester les autres rôles, renseignez l’adresse e-mail et le mot de passe dans le formulaire, puis cliquez sur **Sign in securely**.

**Mot de passe commun à tous les comptes de démonstration : `CryptHealth!2026`**

- Médecin à Alger, Dr. Sara Benali : `sara@crypthealth.demo`.
- Médecin à Oran, Dr. Yacine Amrani : `yacine@crypthealth.demo`.
- Médecin à Constantine, Dr. Lina Haddad : `lina@crypthealth.demo`.
- Patiente, Amina Mansouri : `amina@crypthealth.demo`.
- Directeur de l’hôpital Mustapha Pacha : `hospital@crypthealth.demo`.
- Autorité sanitaire de la Wilaya d’Alger : `wilaya@crypthealth.demo`.
- Délégué du ministère : `ministry@crypthealth.demo`.

La base de démonstration initiale contient **18 patients fictifs et 25 dossiers**. Ces nombres augmentent lorsque vous créez des dossiers. Amina possède déjà des dossiers de deux médecins différents.

Pour vous déconnecter, cliquez sur l’icône **Sign out**, en haut à droite. Elle permet de changer de rôle pendant les tests.

## 3. Repérer les espaces de l’application

Le menu de gauche dépend du compte connecté :

- **Overview** : résumé des données auxquelles votre compte a accès.
- **Patients** : patients rattachés au médecin connecté.
- **Medical records** ou **My records** : liste des dossiers accessibles au médecin ou au patient.
- **Health analytics** : statistiques pour l’hôpital, la Wilaya ou le ministère.
- **Research lab** : expériences sur des données synthétiques, pour les médecins et les responsables organisationnels.
- **Security & keys** : clés d’hôpital et journal d’activité, pour les responsables organisationnels.
- **My profile** : identité, rôle et identifiant du compte.

Un responsable organisationnel ne peut pas ouvrir le contenu clinique des dossiers. Un médecin ne peut ouvrir que les dossiers qu’il a lui-même créés. Un patient peut consulter ses propres dossiers, même lorsqu’ils proviennent de plusieurs médecins.

## 4. Utiliser l’espace médecin

Connectez-vous avec **Sara** pour ce parcours.

### Ajouter un nouveau patient

1. Ouvrez **Patients**.
2. Cliquez sur **Add patient**.
3. Renseignez le nom, l’adresse e-mail et un mot de passe initial d’au moins 12 caractères. Vous pouvez également renseigner la date de naissance, le sexe et le téléphone.
4. Cliquez sur **Create patient account**.
5. Le patient apparaît dans votre liste. Il peut se connecter avec l’adresse et le mot de passe définis.

Conservez les identifiants de ce compte de test pour vérifier ensuite l’espace patient. L’application n’envoie pas d’e-mail et ne propose pas encore de récupération de mot de passe.

### Rattacher un patient qui existe déjà

1. Demandez au patient son identifiant de compte, visible dans **My profile**.
2. Dans **Patients**, cliquez sur **Link existing**.
3. Saisissez l’identifiant. Pour Amina dans la démonstration, utilisez **`patient-001`**.
4. Cliquez sur **Connect patient**.

Cette opération réutilise le profil existant. Elle ne donne pas accès aux anciens dossiers créés par un autre médecin. La vérification du consentement du patient et de l’identité professionnelle du médecin reste à ajouter pour un usage réel.

### Créer un dossier médical

1. Depuis **Overview** ou **Medical records**, cliquez sur **New medical record**.
2. Choisissez le patient.
3. Choisissez un code de maladie et un état : **Active**, **Follow-up** ou **Resolved**.
4. Renseignez **Diagnosis** et **Treatment**. **Notes** est facultatif.
5. Cliquez sur **Encrypt & save record**.

Le service chiffre le contenu clinique avant son stockage dans la base. Plusieurs dossiers du même médecin pour le même patient peuvent être créés le même jour. Les états correspondent aux informations saisies lors de la création ; l’application ne propose pas encore de modification ou de suppression des dossiers.

### Rechercher et ouvrir un dossier

Dans **Medical records**, recherchez par patient, médecin ou date avec la barre de recherche. Utilisez la liste des codes pour filtrer par maladie. Ce filtre utilise un index cryptographique d’égalité.

Cliquez sur **Open record**. Le service vérifie l’intégrité du dossier avant d’afficher le diagnostic, le traitement et les notes. Le message **Integrity verified** confirme cette vérification. Si elle échoue, le contenu n’est pas affiché.

La section **Inspect encrypted storage representation** montre la représentation chiffrée enregistrée. Fermez la fenêtre avec **Close record** lorsque vous avez terminé. L’ouverture du dossier est journalisée.

## 5. Utiliser l’espace patient

Connectez-vous avec **Amina**.

1. Ouvrez **My records** pour consulter votre historique.
2. Repérez les dossiers de Sara et de Yacine.
3. Cliquez sur **Open record** pour consulter un dossier.
4. Ouvrez **My profile** pour retrouver l’identifiant à transmettre à un autre médecin.

Le patient ne peut pas créer de dossier ni accéder aux dossiers d’un autre patient. Il n’a pas accès au laboratoire ou aux statistiques organisationnelles.

**Aucune clé clinique ne doit être saisie manuellement.** Conformément au choix du rapport prioritaire, les clés sont gérées par un service de développement. Le mot de passe du compte sert à l’authentification ; il ne constitue pas la clé de chiffrement des dossiers.

## 6. Tester les statistiques de santé

Connectez-vous avec le compte du directeur, de la Wilaya ou du ministère, puis ouvrez **Health analytics**.

Le périmètre dépend du rôle :

- Directeur : son hôpital.
- Autorité de Wilaya : les hôpitaux de sa Wilaya.
- Ministère : l’ensemble des hôpitaux de la démonstration.

### Publier un comptage protégé

1. Dans **Disease category**, choisissez une maladie.
2. Dans **Privacy parameter ε**, choisissez une valeur.
3. Cliquez sur **Release protected count**.
4. Consultez le résultat dans **Published releases**.

Le résultat compte les **patients distincts**, puis ajoute un bruit aléatoire. Plusieurs visites du même patient pour une même maladie ne sont pas comptées comme plusieurs personnes. Le symbole **≈** indique que le résultat publié n’est pas le comptage exact.

Une valeur de ε plus petite protège davantage les individus, avec davantage de bruit. Une valeur plus grande réduit le bruit mais consomme plus de budget par réponse.

### Comprendre le budget

Le budget initial est de **5 ε**, partagé entre tous les comptes organisationnels et tous les périmètres. Il est conservé après redémarrage de l’application.

Une nouvelle réponse consomme le ε choisi. Une requête strictement identique, avec le même périmètre, le même ε et le même état du jeu de dossiers, réutilise la réponse déjà publiée : elle ne consomme pas de budget supplémentaire. Après ajout d’un dossier, une nouvelle publication peut consommer de nouveau du budget.

Lorsque le budget est épuisé, les nouvelles publications sont refusées. Les anciennes réponses restent consultables. L’interface ne propose pas de remise à zéro du budget.

## 7. Utiliser le laboratoire de recherche

Ouvrez **Research lab** avec un compte médecin ou organisationnel. Ces expériences utilisent leurs propres données synthétiques, sans exploiter le texte clinique de vos dossiers.

### Onglet Synthetic data

1. Choisissez **1 000**, **10 000** ou **100 000** enregistrements.
2. Conservez une graine aléatoire, par exemple **42**, pour reproduire les mêmes données avec les mêmes paramètres et la même version du générateur.
3. Choisissez une distribution de codes : **Zipf** pour quelques codes très fréquents, ou **Uniform** pour des codes équiprobables.
4. Choisissez la distribution des mesures numériques.
5. Cliquez sur **Generate dataset**.
6. Consultez le volume, le temps de génération et les fréquences.
7. Téléchargez le fichier avec **Download Parquet**, ou les résultats avec **Export results**.

Le fichier Parquet exporté contient des données synthétiques en clair. Il ne s’agit pas d’un export des patients de l’application ni d’un fichier Parquet chiffré.

### Onglet Algorithm benchmarks

Cliquez sur **Run benchmarks** et attendez la fin des mesures. Évitez de lancer simultanément des tâches lourdes si vous souhaitez comparer plusieurs exécutions.

Les résultats comparent AES-GCM, ChaCha20-Poly1305, AES-CTR et AES-CBC : débit de chiffrement/déchiffrement, enregistrements par seconde et surcoût de stockage. CTR et CBC sont des références de comparaison sans authentification ; les dossiers médicaux utilisent AES-256-GCM.

Les opérations de hachage, de dérivation et d’échange de clés disposent également de mesures. **Export results** télécharge les résultats et leur contexte. Les vitesses sont mesurées sur votre ordinateur ; elles ne sont pas recopiées du rapport.

Le formulaire **Estimate encryption cost** permet d’estimer le temps pour un nombre de dossiers à partir des mesures locales. Cette projection exclut notamment les accès disque et le réseau ; elle ne prédit pas les performances d’un cluster réel.

### Onglet Security experiments

Cliquez sur **Run experiments** pour observer :

- le rejet d’un texte chiffré, d’un nonce ou d’un contexte d’authentification modifié ;
- la différence entre l’authentification d’un message et la protection contre sa répétition ;
- l’information révélée par la fréquence des index déterministes ;
- les collisions sur de petits nonces pédagogiques ;
- l’erreur introduite par le mécanisme de Laplace selon ε.

Les petits nonces de ces expériences ne sont pas utilisés pour protéger les dossiers. Les résultats d’attaque illustrent des mécanismes sur des données synthétiques ; ils ne représentent pas des taux de risque mesurés sur de vrais patients.

Les résultats récents du laboratoire sont conservés par compte. Revenir sur un onglet permet de retrouver son dernier résultat enregistré.

## 8. Consulter les clés et le journal d’activité

Ouvrez **Security & keys** avec un compte organisationnel.

La page présente la hiérarchie de chiffrement, les zones des hôpitaux, leur version de clé et les 50 derniers événements accessibles dans votre périmètre. Les événements comprennent les connexions, les créations et ouvertures de dossiers, les publications statistiques et les rotations de clés. Le texte clinique et les clés ne sont pas inscrits dans ce journal.

### Faire une rotation de clé

Cette action est réservée au compte **Ministry** :

1. Repérez un hôpital dans **Hospital encryption zones**.
2. Cliquez sur **Rotate key**.
3. Vérifiez l’hôpital dans la fenêtre de confirmation.
4. Cliquez sur **Rotate encryption key**.
5. La version augmente ; une notification indique le nombre de secrets de dossiers réenveloppés.

Les dossiers restent lisibles après cette rotation. Pour le vérifier, reconnectez-vous avec Sara et ouvrez un dossier de son hôpital.

Le service de clés est local et ne constitue pas un KMS de production isolé. Le journal applicatif n’est pas un registre immuable résistant à un administrateur malveillant.

## 9. Parcours de démonstration conseillé

Ce parcours permet de présenter les fonctions principales en quelques minutes :

1. **Sara** : ouvrir **Patients**, puis le profil d’Amina avec **View patient**.
2. **Sara** : créer un dossier de test pour Amina et le rouvrir ; vérifier **Integrity verified**.
3. **Amina** : consulter **My records** ; retrouver le nouveau dossier et un dossier de Yacine.
4. **Ministère** : publier un comptage dans **Health analytics**, puis répéter exactement la même requête ; constater la réutilisation sans nouvelle dépense de budget.
5. **Ministère** : faire une rotation de clé pour Mustapha Pacha et consulter le journal.
6. **Sara** : rouvrir son dossier après la rotation pour vérifier qu’il reste lisible.
7. **Sara ou ministère** : générer un jeu synthétique, télécharger le Parquet, puis lancer un benchmark et une expérience de sécurité.

## 10. Exécuter les expériences depuis le terminal

Le navigateur limite la génération à 100 000 lignes. Les scripts permettent d’étudier des volumes supérieurs, jusqu’à 10 millions pour le générateur :

```powershell
.\.venv\Scripts\python.exe simulate.py --records 1000000 --seed 42
.\.venv\Scripts\python.exe bench.py --mib 64
.\.venv\Scripts\python.exe attacks.py --records 100000 --seed 42
.\.venv\Scripts\python.exe integrity.py
```

Les sorties sont enregistrées dans `results/`. `integrity.py` démontre la détection de suppression, remplacement et réordonnancement à l’aide d’un manifeste signé. Cette démonstration ne modifie pas les dossiers médicaux.

Pour Spark local, installez Java 21 et PySpark, puis utilisez les commandes documentées dans le `README.md`. Sans ces dépendances, aucun résultat Spark n’est fabriqué. HDFS, Kafka, un KMS de production, les évaluations homomorphes et Parquet Modular Encryption ne sont pas fournis comme services opérationnels dans ce prototype.

## 11. Résoudre les problèmes courants

### La page ne s’ouvre pas

Vérifiez que le terminal du serveur est toujours ouvert et affiche `Running on http://127.0.0.1:5000`. Utilisez cette adresse sur le même ordinateur que le serveur. Si le port est déjà utilisé, vérifiez si une autre instance de l’application est déjà lancée avant d’en démarrer une seconde.

### Un module Python est introuvable

Installez les dépendances avec le même interpréteur que celui utilisé pour démarrer le serveur :

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### La connexion échoue

Vérifiez l’adresse du compte et le mot de passe commun, en respectant les majuscules et les signes. Après trop de tentatives, attendez une minute. Si vous avez démarré une nouvelle base sans données de démonstration, les comptes présentés ici ne sont pas créés automatiquement.

### La session doit être actualisée

Rechargez la page, puis reconnectez-vous si nécessaire. Les sessions expirent après huit heures.

### Le budget statistique est épuisé

Consultez les publications existantes ou répétez une requête déjà publiée pour le même état des dossiers. La limite est volontaire et ne se réinitialise pas au redémarrage.

### Un dossier ne peut plus être déchiffré

Ne supprimez pas et ne remplacez pas les fichiers de clés pour tenter de corriger le problème. Une clé absente ou différente, ou un dossier altéré, peut empêcher le déchiffrement. Conservez la base et les clés correspondantes ensemble dans vos procédures de sauvegarde, avec des protections d’accès séparées.

## 12. Conserver le projet et partager son code

Le dépôt public `wassimLNS/tp3app1` contient le code, les tests, les documents de conception, ce guide et les fichiers de travail accessibles : résultats d'expériences, fichiers Parquet synthétiques, texte extrait du rapport, captures de pages du PDF, bibliothèque d'extraction `.tools/` et caches Python. Le fichier `.gitignore` a été supprimé à la demande du propriétaire.

Deux fichiers restent uniquement sur l'ordinateur : `instance/kms/root.key` et `instance/crypthealth.sqlite3`. Le contrôle automatique de publication a refusé l'envoi public de la clé racine et de la base chiffrée qu'elle protège. Ces fichiers ont été retirés de la sélection Git sans être supprimés du disque. Le cache temporaire de pytest est également absent, ses permissions locales empêchant sa lecture ; il n'est pas nécessaire au fonctionnement de l'application.

Un nouveau clonage crée donc une nouvelle base de démonstration et de nouvelles clés au premier démarrage. Les résultats synthétiques exportés restent présents dans le dépôt. Le budget statistique de la nouvelle base démarre à 5 ε.

Pour continuer les essais sur votre installation existante, conservez votre dossier `instance/`. La base et sa clé doivent rester associées. Sans `.gitignore`, une commande générale telle que `git add .` peut sélectionner les fichiers locaux : vérifiez toujours la liste des fichiers avant un prochain envoi.

Avant tout usage réel, il faut notamment un service de clés isolé, HTTPS, une vérification des professionnels, un parcours de consentement patient et une revue de sécurité. L'application actuelle écoute uniquement sur l'ordinateur local et ne doit pas recevoir de véritables données médicales.
