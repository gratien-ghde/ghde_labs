# Manuel participant

## 1. Accéder au lab

Le formateur transmet un lien individuel. Rejoindre le réseau de formation indiqué, ouvrir le lien dans le navigateur et attendre l'activation. Ne pas partager le lien. Il n'est utilisable qu'une fois ; le navigateur conserve ensuite l'accès. Si expiré, utilisé dans un autre navigateur ou après déconnexion, demander un renouvellement. Ne pas installer Python, Docker ni terminal local.

Le portail présente l’état de l’environnement dans l’en-tête et les informations de session dans un résumé compact au-dessus du contenu. La barre latérale à gauche reste visible pendant le défilement, y compris sur les petits écrans. Elle donne accès à cinq vues :

| Onglet | Contenu |
| --- | --- |
| Parcours | Activités, consignes, ressources et livrables attendus ; le détail des challenges Juice Shop est dans Progression. |
| Applications | Terminal, éditeur de fichiers et applications du lab. |
| Progression | Indicateurs de suivi et détail, distincts des notes. |
| Évaluation | Notes publiées, note globale, historique, demandes et téléchargement des données d’évaluation associées. |
| Mes fichiers | Export du workspace, restauration complète ZIP, export des ressources accessibles. |

Le portail s'ouvre sur Parcours. Changer de vue conserve le contenu et les saisies en cours sans lancer une nouvelle collecte ni modifier les résultats. Le bouton Actualiser relit l'environnement en conservant l'onglet courant ; les boutons d'actualisation des notes et de progression gardent leur fonctionnement. Si NEW/STOPPED ou indisponible, prévenir le formateur. Les applis peuvent s'ouvrir dans d'autres onglets. La messagerie reste accessible depuis chaque vue.

## 2. Applications APPSEC

| Application | Utilisation |
|---|---|
| Workstation / terminal | Shell Linux Bash dans votre conteneur |
| Editor | Éditeur et gestionnaire de fichiers de votre workspace |
| Juice Shop | Challenges de sécurité applicative définis par le formateur |
| WebGoat | Leçons pratiques ; compte local à créer dans l'application si demandé |
| WebWolf | Application d'accompagnement WebGoat |

Respecter le périmètre et uniquement les cibles pédagogiques attribuées. Le compte WebGoat est propre à l'application de votre session : le mot de passe n'est pas requis pour la remontée Juice Shop et n'est pas à communiquer au formateur.

## 3. Répertoires de travail

```text
/home/student/workspace/
├── exercises/
├── projects/
├── exchange/
└── livrable/
/opt/ressources/
/opt/correction/
```

| Emplacement | Usage |
|---|---|
| exercises | Exercices et brouillons |
| projects | Projets, code et dossiers de travail |
| exchange | Documents et retours du formateur |
| livrable | Fichiers à remettre pour évaluation |
| /opt/ressources | Ressources du lab (lecture seule au montage) |
| /opt/correction | Corrigés de référence après publication |

Vous pouvez créer vos propres répertoires sous workspace. Les corrigés et ressources ne font pas partie de la racine modifiable de l'éditeur ; les consulter via le terminal, copier les ressources nécessaires dans workspace si autorisé. Le dossier correction peut être vide tant que rien n'a été publié.

## 4. Terminal Web

Exemple autonome de vérification des dossiers et création d'un livrable :

```bash
whoami
hostname
pwd
ls -la ~/workspace
ls -la /opt/ressources
ls -la /opt/correction
cd ~/workspace/livrable
printf 'Mon rapport de TP\n' > rapport.txt
nano rapport.txt
```

L'utilisateur habituel est student. vim/vi et nano sont disponibles dans l'image actuelle. Dans nano : Ctrl+O pour enregistrer, Entrée puis Ctrl+X pour quitter. Ne pas travailler uniquement dans /tmp, ou ailleurs que workspace si le formateur doit collecter vos fichiers.

## 5. Éditeur graphique et fichiers

Ouvrir Editor depuis Mes applications. Il utilise le même workspace que le terminal. Dans l'arborescence, entrer dans un dossier, remonter avec la flèche et sélectionner un fichier texte. Créer un fichier/dossier, enregistrer le contenu, rafraîchir l'arborescence si le terminal a créé un fichier. Ne pas écraser une version modifiée simultanément : si conflit de révision, relire avant d'enregistrer.

Dans le gestionnaire : sélectionner une entrée, utiliser les fonctions de copie/coupe/collage, déplacement, renommage et suppression ; les suppressions demandent de la prudence. Les uploads acceptent des fichiers et répertoires via les sélecteurs ou drag-and-drop depuis le PC. Les dossiers dépendent du support navigateur. Pour récupérer un fichier ou un dossier, utiliser Download / ZIP ou le glisser-déposer sortant lorsque le navigateur le prend en charge. La méthode fiable entre navigateurs reste le téléchargement explicite.

Limites principales : texte éditable 1 Mio, 2 000 entrées par répertoire, transfert individuel jusqu'à 100 Mio selon le parcours de transfert, taille fragment direct 12 Mio ; pièces binaires téléchargeables mais pas éditables comme texte. Les limites de ZIP et du navigateur peuvent également s'appliquer. Les fichiers spéciaux et liens symboliques ne sont pas un mode de transfert pris en charge.

## 6. Progression et chat

Votre parcours pratique récapitule la sélection d'objectifs. Ma progression affiche les challenges Juice Shop demandés et leur état réel au moment de la lecture (résolus, restant, exceptions et date). Ouvrir le portail, cliquer sur Actualiser ou sur Actualiser la progression interroge le lab démarré, sans intervention du formateur. Si le lab est occupé, patienter quelques secondes et réessayer. Si le lab est arrêté, un ancien relevé enregistré peut être affiché et identifié comme tel ; aucun résultat récent n'est inventé. Cette consultation n'est ni une collecte officielle des travaux ni une note. 

### Mon évaluation

Le formateur peut publier une évaluation pratique Juice Shop ou une grille remplie manuellement. Dans Mon évaluation, cliquer Actualiser pour consulter le dernier résultat publié : score en pourcentage, points obtenus/possibles, seuil éventuel, détail des critères et retour du formateur. Ouvrir Historique des évaluations publiées pour consulter les résultats antérieurs et leurs feedbacks. Les challenges désactivés sont exclus du barème des nouvelles évaluations. Si aucun résultat n'a été publié, aucune note n'est affichée. Les brouillons et les résultats des autres participants ne sont pas visibles. Pour une grille manuelle, les points et commentaires associés à chaque critère sont également visibles lorsque le formateur les publie. Plusieurs évaluateurs peuvent être affectés ; chaque publication possède son propre résultat et intitulé. Une évaluation non publiée ne montre aucune note. Une publication d’un évaluateur retiré reste visible comme historique. La note globale pondérée du lab, provisoire ou définitive, apparaît dans Mon évaluation. La progression et la note sont distinctes : résoudre un nouveau challenge actualise la progression, mais la note publiée ne change qu'après une nouvelle évaluation validée et publiée par le formateur.

Pour contacter le formateur : cliquer sur Chat en bas à droite. Choisir la conversation privée ou la discussion de groupe si autorisée. Un badge rouge indique les messages non lus. Le message privé n'est pas visible des autres participants ; la discussion de groupe est visible des membres autorisés. Pas de transmission de fichiers via chat : utiliser les modalités de remise données par le formateur.

## 7. Remettre son travail

Enregistrer tout travail dans workspace et les documents finaux dans livrable (les projets et autres sous-dossiers peuvent aussi être collectés). Prévenir le formateur que le travail est prêt. Ce dernier collecte et exporte. La demande d’évaluation manuelle permet de signaler les critères prêts à examiner, avec capture facultative ; elle n’est pas une soumission officielle à Moodle. Aucune synchronisation Moodle n’est livrée.

Avant Reset/Recreate/Destroy, télécharger vos travaux si demandé. Une session STOPPED préserve normalement l'environnement, mais une recréation/destruction efface les données non sauvegardées. Une copie collectée sur l'hôte est distincte de votre espace de travail. Ne pas présumer que toutes vos modifications ont déjà été collectées.

## Progression globale et progression par évaluateur

Dans **Ma progression**, la première barre correspond à la progression globale, suivie du détail de chaque évaluateur affecté. Le poids indique sa contribution au total. Le bouton **Actualiser la progression** lit la progression Juice Shop directement lorsque votre environnement fonctionne. Pour une évaluation manuelle, la progression indique combien de critères le formateur a évalués, indépendamment des points obtenus. Une progression de suivi à 100 % n’implique ni que tout le travail attendu a été réalisé, ni que l’évaluation est réussie. La première barre combine les challenges résolus et la couverture de correction ; elle n’est pas une note. Les notes et commentaires ne sont visibles dans **Mon évaluation** qu'après publication. Un tiret signifie qu'une mesure nécessaire n'est pas encore disponible.

## Résultats intermédiaires

Le formateur peut publier une évaluation manuelle en cours. Dans **Mon évaluation**, le résultat apparaît comme provisoire, calculé en divisant les points obtenus par le barème total affecté à cette évaluation (10 points acquis sur 100 donnent 10 %) ; aucune décision de réussite n'est affichée. Les critères sont affichés dépliés par défaut pour une publication partielle : chaque critère évalué indique les points obtenus, chaque critère en attente indique « Non évalué » et son maximum. La progression (nombre de critères évalués) est distincte de la note provisoire. Si le formateur modifie les critères affectés au participant, la progression suit la nouvelle grille ; les publications précédentes conservent leurs critères et les points d’origine. Les notes provisoires des publications antérieures à 05.3.5.7.3 sont affichées selon la règle corrigée du barème complet ; les notes finales restent inchangées. Les publications successives restent accessibles dans l'historique ; une nouvelle publication définitive remplace la vue courante mais n'efface pas les résultats intermédiaires.

## Note globale du lab (05.3.6)

Dans **Mon évaluation**, Actualiser recharge les publications du formateur et la note globale du lab. La synthèse indique les évaluateurs affectés, leur poids, leur note publiée et leur statut. En attente signifie qu'aucune note applicable n'est publiée ; ce n'est pas une note de zéro. Une évaluation partielle est explicitement provisoire. Tant qu'un évaluateur de poids positif n'a pas de résultat définitif applicable, le total reste provisoire ; sans aucun résultat pondéré publié, il reste sans note. Les évaluations de poids nul restent consultables mais n'entrent pas dans le total. La progression pratique mesure l'avancement et peut différer de la note. Les détails et l'historique de chaque évaluateur restent accessibles. Une modification du barème ou des objectifs peut nécessiter une nouvelle publication ; une modification des poids recalcule la note globale.

## Publications Juice Shop en cours de formation (05.3.6.1)

Les notes Juice Shop publiées pendant la formation sont signalées comme provisoires. La note calcule les points pondérés obtenus sur les challenges affectés éligibles ; les challenges non résolus comptent zéro. Le détail indique les états Résolu et Non résolu. Même un score de 100 % peut être provisoire. La note devient définitive lorsque le formateur clôture et publie le résultat final, indépendamment du taux de challenges résolus. Le portail ne publie pas une note automatiquement à la résolution d'un challenge. Cliquer Actualiser dans Mon évaluation pour consulter la dernière publication. L'historique conserve chaque publication et chaque feedback. La note globale du lab reste provisoire tant qu'un évaluateur requis n'a pas de publication finale applicable. Il n'y a pas de bouton de clôture participant à ce stade.

## Améliorer un travail après une première notation (05.3.6.2)

Le formateur peut publier une note provisoire de votre travail même si tous les critères ont été évalués. Dans **Mon évaluation**, une grille peut ainsi afficher 100 % de réalisation (tous les critères évalués) et une note de 60 % provisoire. Vous pouvez améliorer le travail et le remettre à disposition du formateur pour une nouvelle notation. Consultez le feedback général et les commentaires associés aux critères. Les publications précédentes restent dans l'historique. La nouvelle note n'est visible qu'après publication par le formateur. La finalisation est une action distincte ; aucune décision de réussite n'est affichée tant que la publication reste provisoire.


## Demander une évaluation ou une réévaluation (05.3.6.3)

1. Dans l’onglet **Évaluation**, section **Demandes d’évaluation**, sélectionner les critères du travail réalisé ou amélioré. Vous pouvez ajouter un commentaire pour indiquer le document et les améliorations.
2. Enregistrer vos fichiers dans le workspace. Si le lab est démarré, cocher facultativement **Joindre une capture du workspace** : une version du workspace complet est collectée pour le formateur (les ressources standard sont capturées séparément). Ne pas modifier les fichiers pendant la copie. Si la capture échoue, aucune demande n’est créée ; réessayer ou demander sans capture.
3. Cliquer **Demander une évaluation / réévaluation**. Une seule demande ouverte par évaluateur est possible. Actualiser la section pour voir la prise en charge, le résultat publié et la clôture. Vous pouvez annuler une demande encore en attente.
4. Si le formateur publie un résultat partiel, vous pouvez améliorer le travail puis demander une nouvelle réévaluation lorsque la demande précédente est clôturée. Une note finale publiée ferme les nouvelles demandes sur cette grille ; contacter le formateur si une réouverture est nécessaire.

Un message dans le chat reste possible, mais ne constitue pas une demande officielle. Les anciennes demandes et leurs statuts figurent dans l’historique.


## Import / export du workspace (05.4.2.3)

Dans **Mes fichiers**, lorsque le lab et son éditeur sont démarrés :

- **Télécharger le workspace** : archive ZIP de `/home/student/workspace/`, fichiers et dossiers directement à la racine (format historique avec wrapper si un élément de premier niveau est nommé workspace), données y compris fichiers cachés portables, dossiers vides. Les dépendances installées, fichiers hors workspace et état des applications ne sont pas sauvegardés.
- **Restaurer mon workspace** : télécharger d’abord une sauvegarde de l’espace actuel, fermer l’éditeur et les terminaux (ainsi que tout programme qui écrit dans le workspace), sélectionner un ZIP au format direct ou avec la seule racine historique workspace/, cliquer Prévisualiser la restauration, vérifier ajouts/modifications/suppressions, cocher la confirmation puis Restaurer. La restauration complète remplace le contenu courant : les fichiers absents de l’archive sont supprimés. Les quatre dossiers pédagogiques sont conservés/créés. Après succès, rouvrir les applications. En cas de message d’erreur ou de rupture de connexion, vérifier le contenu avant de recommencer.
- **Télécharger les ressources** : archive de `/opt/ressources/` lisible depuis le conteneur étudiant. Aucun accès à `/opt/correction/` ni aux fichiers privés du formateur. Un corrigé explicitement publié dans `workspace/exchange/` est une copie accessible au participant et fait donc partie du workspace.
- Dans **Évaluation**, chaque évaluateur actif et compatible affiche **Télécharger mes dernières données d’évaluation**, même avant publication. Juice Shop : JSON horodaté des données concernant les challenges attribués, en direct si le lab tourne ou dernière observation enregistrée valide si arrêté. Reporting : ZIP des productions présentes aux emplacements des activités associées, éventuellement incomplètes. Ce téléchargement ne correspond pas nécessairement à une ancienne version évaluée. Il ne déclenche aucune tentative, notation ni publication.

Limites : ZIP classique sans chiffrement, 116 Mio au transport, 100 Mio décompressés, 10 000 entrées au maximum, chemins portables et uniquement fichiers ordinaires/dossiers. Les liens et fichiers spéciaux provoquent un refus, sans export incomplet présenté comme réussi. Le contenu des fichiers n’est pas exécuté ni analysé comme un antivirus ; les permissions Unix et propriétaires ne sont pas restaurés. La restauration demande une image workstation 05.4.2.3.2 (API archive v2) et un système de fichiers prenant en charge l’échange atomique de deux répertoires. Aucun import dans les ressources. Les fichiers individuels et dossiers restent gérés depuis l’éditeur.
