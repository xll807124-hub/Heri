from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("foundation", "0002_initial")]

    operations = [
        migrations.RunSQL(
            sql="""
            DO $guard$ BEGIN
              IF EXISTS (
                SELECT 1 FROM inventory_restore
                GROUP BY order_item_id HAVING count(*) > 1
              ) THEN
                RAISE EXCEPTION 'inventory restore has multiple paths for one order item';
              END IF;
              IF EXISTS (SELECT 1 FROM inventory_restore WHERE quantity <> 1) THEN
                RAISE EXCEPTION 'inventory restore must refer to one order item unit';
              END IF;
            END $guard$;
            ALTER TABLE inventory_restore
              ADD CONSTRAINT inventory_restore_one_unit CHECK (quantity = 1);
            CREATE UNIQUE INDEX inventory_restore_one_path_per_item
              ON inventory_restore (order_item_id);
            """,
            reverse_sql="""
            DROP INDEX inventory_restore_one_path_per_item;
            ALTER TABLE inventory_restore DROP CONSTRAINT inventory_restore_one_unit;
            """,
        ),
    ]
