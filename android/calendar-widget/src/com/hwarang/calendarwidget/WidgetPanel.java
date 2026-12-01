package com.hwarang.calendarwidget;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.text.format.DateUtils;
import org.json.JSONArray;
import org.json.JSONObject;
import java.time.Instant;
import java.util.ArrayList;

public final class WidgetPanel extends Activity {
    private static final String INBOX = "/calendar?view=mobile-calendar&feedback=inbox";
    private void open(String path) {
        if (path.startsWith("/") && !path.startsWith("//") && !path.contains("\\")) {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://hwarang-calendar.streamlit.app" + path)));
        }
        finish();
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        JSONObject config = WidgetStyle.read(this).panel();
        if (config == null) config = new JSONObject();
        AlertDialog.Builder dialog = new AlertDialog.Builder(this).setNegativeButton("닫기",(d,w)->finish());
        if (getIntent().getBooleanExtra("menu",false)) {
            JSONArray menu = config.optJSONArray("menu");
            ArrayList<String> labels = new ArrayList<>(), paths = new ArrayList<>();
            if (menu != null) for (int i=0;i<menu.length();i++) {
                JSONObject item=menu.optJSONObject(i);
                if (item!=null && item.has("path")) { labels.add(item.optString("label")); paths.add(item.optString("path")); }
            }
            if (labels.isEmpty()) { labels.add("받은 피드백"); paths.add(INBOX); }
            dialog.setTitle("더보기").setItems(labels.toArray(new String[0]),(d,i)->open(paths.get(i)));
        } else {
            WidgetData data = new WidgetData(this);
            String message;
            try {
                JSONObject cache=data.cachedMonth(MonthWidget.shown(data),data.prefs.getBoolean("team",false));
                JSONArray rows=cache.optJSONArray("feedback_summary"), fields=config.optJSONArray("fields");
                if(fields==null) fields=new JSONArray("[\"day\",\"title\",\"author\",\"count\",\"latest\"]");
                ArrayList<String> groups=new ArrayList<>();
                if(rows!=null) for(int i=0;i<rows.length();i++){
                    JSONObject row=rows.getJSONObject(i);
                    ArrayList<String> parts=new ArrayList<>();
                    for(int n=0;n<fields.length();n++){
                        String field=fields.optString(n), value=row.optString(field,"");
                        if(value.isEmpty()) continue;
                        if(field.equals("latest")) value=DateUtils.getRelativeTimeSpanString(Instant.parse(value).toEpochMilli(),System.currentTimeMillis(),DateUtils.MINUTE_IN_MILLIS).toString();
                        if(field.equals("count")) value="피드백 "+value+"건";
                        parts.add(value);
                    }
                    groups.add(String.join(" · ",parts));
                }
                message=rows==null?"위젯을 새로고침하면 알림을 확인할 수 있습니다.":groups.isEmpty()?config.optString("empty","미확인 피드백이 없습니다."):String.join("\n\n",groups);
            } catch(Exception unavailable) { message="알림을 확인하려면 위젯을 새로고침해 주세요."; }
            dialog.setTitle(config.optString("title","피드백 알림")).setMessage(message)
                .setPositiveButton(config.optString("open","웹앱에서 보기"),(d,w)->open(INBOX));
        }
        dialog.setOnCancelListener(d->finish()).show();
    }
}
