"""Numéro de téléphone unique parmi les seuls numéros vérifiés.

Revision ID: b1e4a7c9d203
Revises: 4506c18d7fd6
Create Date: 2026-12-15

Lot 1.14. `users.phone` était unique sur toute la table : un numéro
seulement DÉCLARÉ (à l'inscription, ou dans `send-otp` sans aller jusqu'au
code) bloquait pour toujours son vrai titulaire, qui recevait 409 « numéro
déjà utilisé ». N'importe qui pouvait ainsi confisquer le numéro d'un tiers.

Désormais seul un numéro prouvé par OTP est réservé :
  • `uq_users_phone_verifie` : index unique partiel `WHERE phone_verified`
    (deux comptes vérifiés ne partagent jamais un numéro : la connexion par
    téléphone et le mot de passe oublié par SMS, lot 3.8, n'en désignent
    qu'un) ;
  • `ix_users_phone` redevient un index simple (recherches par numéro).

Ordre : l'index partiel est créé AVANT la suppression de l'ancien index
unique, pour que la table ne passe à aucun moment sans garde. Sur la base
de production, l'index partiel se crée sans erreur : l'ancien index unique
garantit déjà qu'aucun numéro n'est en double.

Compatible avec le code déjà en production : l'ancien code vérifie lui-même
l'unicité avant d'écrire (409), il ne fait que refuser plus que nécessaire
entre la migration et le déploiement.

Retour arrière : l'index unique total revient. Les numéros en double
apparus depuis (comptes non vérifiés qui déclarent le numéro d'un autre)
l'en empêcheraient : ils sont d'abord retirés des comptes NON vérifiés, en
gardant le numéro sur le compte vérifié s'il y en a un, sinon sur le compte
le plus ancien. Un numéro seulement déclaré n'ouvre aucun droit : le perdre
ne change ni le niveau de confiance ni l'accès au compte.
"""
import sqlalchemy as sa
from alembic import op

# Identifiants de révision, utilisés par Alembic.
revision = "b1e4a7c9d203"
down_revision = "4506c18d7fd6"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "uq_users_phone_verifie", "users", ["phone"], unique=True,
        postgresql_where=sa.text("phone_verified"),
        sqlite_where=sa.text("phone_verified"),
    )
    op.drop_index("ix_users_phone", table_name="users")
    op.create_index("ix_users_phone", "users", ["phone"], unique=False)


# Numéros en double retirés avant de rétablir l'unicité totale : pour chaque
# numéro, le compte vérifié le garde (au plus un, par l'index partiel), sinon
# le plus ancien ; seuls des comptes non vérifiés le perdent.
LIBERER_DOUBLONS = """
UPDATE users SET phone = NULL
WHERE id IN (
    SELECT id FROM (
        SELECT id,
               ROW_NUMBER() OVER (
                   PARTITION BY phone
                   ORDER BY CASE WHEN phone_verified THEN 0 ELSE 1 END, created_at, id
               ) AS rang
        FROM users
        WHERE phone IS NOT NULL
    ) classes
    WHERE rang > 1
)
"""


def downgrade():
    op.execute(LIBERER_DOUBLONS)
    op.drop_index("ix_users_phone", table_name="users")
    op.create_index("ix_users_phone", "users", ["phone"], unique=True)
    op.drop_index("uq_users_phone_verifie", table_name="users")
