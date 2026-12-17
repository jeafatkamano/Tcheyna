"""Conclusion déclarée par une partie, confirmée par l'autre.

Revision ID: e3c58a1f6b24
Revises: b1e4a7c9d203
Create Date: 2026-12-16

Lot 2.5 suite (D8). Jusqu'ici, le bailleur concluait seul une location et
la conclusion ouvrait aussitôt les avis croisés : un bailleur pouvait
fabriquer des locations « conclues » pour obtenir ou donner des avis.
Désormais une partie DÉCLARE la conclusion, l'autre la confirme (ou la
conteste) ; sans réponse, elle est confirmée d'office à J+7.

Trois colonnes additives et nullables sur `matches` :
  • conclusion_declaree_par : FK users, la partie qui a déclaré ;
  • conclusion_declaree_le  : date de la déclaration (indexée : la tâche
    nocturne y cherche les échéances) ;
  • conclusion_rappel_le    : date du rappel envoyé la veille de l'échéance
    (un seul rappel).

`completed_at` garde sa colonne : il devient la date de CONFIRMATION, point
de départ des 30 jours d'avis. Les locations déjà conclues ne bougent pas.

Compatible avec le code déjà en production : l'ancien code ignore ces
colonnes (toutes nullables, sans valeur par défaut). La révision peut donc
être appliquée avant le déploiement du nouveau code.

Retour arrière : les colonnes sont supprimées. Une conclusion déclarée et
pas encore confirmée redevient une simple candidature acceptée, que le
bailleur conclut seul comme avant.
"""
import sqlalchemy as sa
from alembic import op

# Identifiants de révision, utilisés par Alembic.
revision = "e3c58a1f6b24"
down_revision = "b1e4a7c9d203"
branch_labels = None
depends_on = None

FK_DECLARANT = "fk_matches_conclusion_declaree_par_users"


def upgrade():
    with op.batch_alter_table("matches") as batch_op:
        batch_op.add_column(sa.Column("conclusion_declaree_par", sa.String(length=36),
                                      nullable=True))
        batch_op.add_column(sa.Column("conclusion_declaree_le", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("conclusion_rappel_le", sa.DateTime(), nullable=True))
        batch_op.create_foreign_key(FK_DECLARANT, "users",
                                    ["conclusion_declaree_par"], ["id"])
        batch_op.create_index("ix_matches_conclusion_declaree_le",
                              ["conclusion_declaree_le"], unique=False)


def downgrade():
    with op.batch_alter_table("matches") as batch_op:
        batch_op.drop_index("ix_matches_conclusion_declaree_le")
        batch_op.drop_constraint(FK_DECLARANT, type_="foreignkey")
        batch_op.drop_column("conclusion_rappel_le")
        batch_op.drop_column("conclusion_declaree_le")
        batch_op.drop_column("conclusion_declaree_par")
