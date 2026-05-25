# Script et Contenu de la Présentation : Medical Data Pipeline

Ce document contient le contenu détaillé pour chaque diapositive (ce qu'il faut écrire sur le slide) ainsi que le discours (ce qu'il faut dire à l'oral) pour la présentation de votre projet.

---

## Slide 1 : Page de Garde
**Titre sur le slide :**
* Pipeline d'Ingénierie et de Versioning de Données Médicales
* (Medical Data Cleaning & Version Control Pipeline)
* Réalisé par : [Vos Noms]
* Encadré par : [Nom du Professeur]

**Ce qu'il faut dire à l'oral :**
> "Bonjour à tous, aujourd'hui nous allons vous présenter notre projet portant sur la mise en place d'un pipeline complet d'ingénierie, de nettoyage, et de versioning de données médicales. L'objectif est de montrer comment automatiser le traitement de données sensibles depuis leur extraction jusqu'à leur préparation pour le Machine Learning."

---

## Slide 2 : Contexte et Objectifs
**Titre sur le slide :** Contexte & Objectifs
**Points sur le slide :**
* **Problématique :** Les données médicales brutes sont souvent non structurées, incomplètes et contiennent des informations sensibles (PHI).
* **Objectifs du projet :**
  1. Automatiser l'extraction des données (Web Scraping).
  2. Assurer l'anonymisation des données médicales.
  3. Mettre en place un système de contrôle de qualité strict (DQV).
  4. Versionner les jeux de données avec DVC pour garantir la reproductibilité.

**Ce qu'il faut dire à l'oral :**
> "Les données de santé sont critiques et nécessitent un traitement rigoureux. Notre objectif était de créer un pipeline de bout en bout qui extrait les données brutes, les nettoie, protège l'identité des patients et vérifie la qualité des données automatiquement, tout en traçant chaque version du dataset avec DVC."

---

## Slide 3 : Architecture Globale du Pipeline
**Titre sur le slide :** Architecture du Projet
**Contenu visuel :** *(Insérez ici l'image du diagramme de l'architecture que vous avez partagée)*

**Ce qu'il faut dire à l'oral :**
> "Voici l'architecture globale de notre solution. Le flux commence par l'interface utilisateur où l'on soumet une URL. Ensuite, le système effectue le scraping, anonymise les données, passe par une barrière de vérification de qualité (DQV), transforme les valeurs, et enfin, versionne le dataset final avec DVC. Nous allons maintenant détailler chacune de ces étapes."

---

## Slide 4 : Étape 1 - Collecte de Données (Scraping)
**Titre sur le slide :** Étape 1 : Scraping et Ingestion
**Points sur le slide :**
* **Outils utilisés :** Bibliothèque `BeautifulSoup` et `Requests` en Python.
* **Processus :**
  * Extraction dynamique des tableaux HTML (`wikitable`) depuis l'URL fournie.
  * Conversion des structures HTML complexes (comme les *MultiIndex*) en DataFrames Pandas exploitables.
  * Gestion de multiples tableaux simultanément.

**Ce qu'il faut dire à l'oral :**
> "Pour la première étape, notre pipeline utilise BeautifulSoup pour se connecter à la source de données, ici une page Wikipédia sur les taux de cancer. Le système est capable d'identifier tous les tableaux de données de la page et de les extraire proprement dans des DataFrames Pandas, prêts pour le nettoyage."

---

## Slide 5 : Étape 2 - Anonymisation (PHI) et Nettoyage
**Titre sur le slide :** Étape 2 : Anonymisation Médicale et Nettoyage
**Points sur le slide :**
* **Anonymisation (PHI) :** Remplacement des noms explicites (ex: les pays) par un `Patient_ID` unique généré via l'algorithme de hachage sécurisé **SHA-256**.
* **Nettoyage des données :**
  * Suppression des caractères non numériques (ex: symboles, crochets).
  * Conversion des types de données (String vers Float).
  * Suppression des lignes entièrement vides.

**Ce qu'il faut dire à l'oral :**
> "L'étape de nettoyage intègre une brique essentielle : la protection des informations de santé (PHI). Nous avons implémenté un système de pseudo-anonymisation qui hache le nom des pays en utilisant SHA-256 pour générer un 'Patient_ID' unique et intraçable. Ensuite, nous nettoyons les valeurs numériques en retirant les caractères parasites."

---

## Slide 6 : Étape 3 - Vérification de Qualité (DQV)
**Titre sur le slide :** Étape 3 : Data Quality Verification (DQV)
**Points sur le slide :**
* Mise en place de règles strictes pour valider les données avant sauvegarde.
* **Contrôles automatisés :**
  1. **Doublons :** Rejet si des identifiants sont en double.
  2. **Valeurs manquantes :** Rejet si une colonne dépasse **15%** de valeurs nulles (Missing Value Threshold).
  3. **Validité du domaine :** Rejet immédiat si des valeurs négatives sont détectées dans les taux de cancer.

**Ce qu'il faut dire à l'oral :**
> "Pour garantir que seules des données fiables alimentent nos futurs modèles, nous avons créé une étape de DQV (Data Quality Verification). Le pipeline vérifie automatiquement trois choses : l'absence de doublons, un seuil tolérable de moins de 15% de valeurs manquantes par colonne, et la validité métier, par exemple s'assurer qu'aucun taux n'est négatif. Si une table échoue, elle est rejetée."

---

## Slide 7 : Étape 4 - Transformation des Données
**Titre sur le slide :** Étape 4 : Transformation (Scaling)
**Points sur le slide :**
* **Objectif :** Préparer les données pour les algorithmes de Machine Learning.
* **Technique appliquée :** *Min-Max Scaling* (Normalisation).
* **Résultat :** Création de nouvelles caractéristiques (Features) où toutes les valeurs numériques sont redimensionnées sur une échelle de 0 à 1.

**Ce qu'il faut dire à l'oral :**
> "Une fois les données validées, elles passent par la phase de transformation. Nous avons implémenté une normalisation *Min-Max Scaling* sur les colonnes numériques. Cela permet de ramener toutes les valeurs sur une échelle commune entre 0 et 1, ce qui est une étape de pré-traitement cruciale pour éviter que les grands nombres ne biaisent les algorithmes d'apprentissage automatique."

---

## Slide 8 : Étape 5 - Versioning avec DVC
**Titre sur le slide :** Étape 5 : Contrôle de Version des Données (DVC)
**Points sur le slide :**
* **Outil :** Data Version Control (DVC).
* **Processus automatisé :**
  * Suivi des fichiers CSV finaux (`dvc add`).
  * Intégration avec Git (`git add .dvc`).
* **Avantage :** Reproductibilité complète. Chaque version du dataset est tracée exactement comme du code source.

**Ce qu'il faut dire à l'oral :**
> "Dans un projet de data science, le code évolue, mais les données aussi. Notre pipeline exécute automatiquement des commandes DVC et Git pour versionner le dataset nettoyé final. Ainsi, nous pouvons facilement revenir à une version précédente des données si une anomalie est détectée plus tard."

---

## Slide 9 : Interface Utilisateur (Fullstack)
**Titre sur le slide :** Interface Utilisateur et Démonstration
**Points sur le slide :**
* **Frontend :** Développé en React.js, offrant une expérience fluide et réactive.
* **Backend :** API REST développée avec FastAPI.
* **Fonctionnalités :** 
  * Soumission de l'URL source.
  * Suivi visuel en temps réel des 5 étapes du pipeline.
  * Prévisualisation des données nettoyées et anonymisées.
  * Bouton d'export pour télécharger le CSV final.

**Ce qu'il faut dire à l'oral :**
> "Pour rendre ce pipeline accessible, nous avons construit une application Fullstack avec React et FastAPI. L'utilisateur entre simplement l'URL des données brutes. L'interface anime la progression des étapes en temps réel : Scraping, Nettoyage, DQV, Transformation, et Versioning. Enfin, elle affiche un aperçu des données prêtes à l'emploi que l'on peut exporter."
*(Astuce : Pendant ce slide, vous pouvez faire une courte démo ou montrer des captures d'écran de l'application)*

---

## Slide 10 : Conclusion & Perspectives
**Titre sur le slide :** Conclusion & Future Work
**Points sur le slide :**
* **Conclusion :** Réussite de l'implémentation d'un pipeline complet respectant les normes de confidentialité (PHI) et de qualité (DQV).
* **Perspectives (Future Work) :**
  * Intégrer la validation des données avec des bibliothèques avancées comme *Great Expectations* ou *Pandera*.
  * Connecter DVC à un stockage Cloud (AWS S3, Google Cloud Storage) pour le travail en équipe.
  * Automatiser le pipeline avec un ordonnanceur (ex: Apache Airflow).

**Ce qu'il faut dire à l'oral :**
> "Pour conclure, nous avons réussi à concevoir un pipeline robuste, automatisé et sécurisé. Pour aller plus loin, nous pourrions remplacer nos contrôles de qualité manuels par l'outil *Great Expectations*, et configurer DVC pour envoyer les datasets vers un cloud comme AWS S3. Merci pour votre attention, nous sommes à votre disposition pour vos questions."
