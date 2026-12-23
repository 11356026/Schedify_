from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from .models import Profile, Event

User = get_user_model()


class RegistrationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username", "last_name", "first_name", "email"]
        labels = {"username":"學生帳號", "first_name":"名字", "last_name":"姓氏", "email":"電子郵件"}
    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit: Profile.objects.create(user=user, role=Profile.STUDENT, department=self.cleaned_data.get("department"))
        return user


class EventForm(forms.ModelForm):
    class Meta:
        model=Event; fields=["title","date","time","description","is_public"]
        widgets={"date":forms.DateInput(attrs={"type":"date"},format="%Y-%m-%d"),"time":forms.TimeInput(attrs={"type":"time"},format="%H:%M"),"description":forms.Textarea(attrs={"rows":3})}
    def __init__(self,*args,manager=False,**kwargs):
        super().__init__(*args,**kwargs)
        if not manager: self.fields.pop("is_public",None)
