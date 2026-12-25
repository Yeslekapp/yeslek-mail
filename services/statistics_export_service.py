from __future__ import annotations

import csv
import io


# ---------------------------
# Statistics CSV export
# ---------------------------

class StatisticsExportService:

    @staticmethod
    def safe_cell(value) -> str:

        text = str(
            value if value is not None else ""
        )

        if text.lstrip().startswith(
            ("=", "+", "-", "@")
        ) or text.startswith(("\t", "\r", "\n")):

            return "'" + text

        return text

    @classmethod
    def export_csv(
        cls,
        statistics: dict,
    ) -> bytes:

        output = io.StringIO(newline="")

        writer = csv.writer(output)

        writer.writerow([
            "date_utc",
            "total",
            "sent",
            "delivered",
            "failed",
            "bounced",
            "pending",
            "uncertain",
            "delivery_rate_percent",
        ])

        for item in statistics["activity"]:

            writer.writerow([
                cls.safe_cell(item["date"]),
                item["total"],
                item["sent"],
                item["delivered"],
                item["failed"],
                item["bounced"],
                item["pending"],
                item["uncertain"],
                item["delivery_rate"],
            ])

        return output.getvalue().encode(
            "utf-8-sig"
        )