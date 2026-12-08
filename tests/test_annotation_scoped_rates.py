from uuid import uuid4,UUID
from decimal import Decimal
import pytest
from fastapi import HTTPException
from tests.test_chat_participant_access import environment
from tests.test_business_finance_workspace import seed
from interpretation_models import InterpretationLanguage
from annotation_models import AnnotationProjectLanguageItem
import customer_annotation_rates as rates
import business_finance as finance
import business_reference_prices as references


def setup_scope(environment):
 db,users=environment
 client,project,_=seed(db)
 a=InterpretationLanguage(id=uuid4(),label='English');b=InterpretationLanguage(id=uuid4(),label='Chinese')
 db.add_all([a,b]);db.flush()
 project.project_types=['text_annotation']
 project.language_items=[AnnotationProjectLanguageItem(id=uuid4(),sequence_no=1,source_language=a),AnnotationProjectLanguageItem(id=uuid4(),sequence_no=2,source_language=b)]
 db.commit()
 return db,users[0],client,project,a,b


def test_scoped_rates_do_not_overwrite_another_language_and_reject_stale_edit(environment,monkeypatch):
 db,user,client,project,a,b=setup_scope(environment)
 monkeypatch.setattr(references,'propagate',lambda *_:None)
 def data(lang,amount):return rates.RateInput(project_type='text_annotation',source_language_id=lang.id,amount=amount,currency='CNY',unit='item',tax_prices={'unit_price_excl_tax':amount})
 first=rates.create_rate(client.id,data(a,'10'),db,user)
 second=rates.create_rate(client.id,data(b,'20'),db,user)
 assert first['id']!=second['id']
 assert len(rates.read_rates(client.id,db,user)['items'])==2
 with pytest.raises(HTTPException) as duplicate:rates.create_rate(client.id,data(a,'30'),db,user)
 assert duplicate.value.status_code==409
 db.rollback()
 changed=rates.update_rate(client.id,UUID(first['id']),rates.RateUpdate(**data(a,'15').model_dump(),revision=1),db,user)
 assert changed['revision']==2
 with pytest.raises(HTTPException) as stale:rates.update_rate(client.id,UUID(first['id']),rates.RateUpdate(**data(a,'16').model_dump(),revision=1),db,user)
 assert stale.value.status_code==409
 db.rollback()
 library=references.library(db,'annotation',client.id)['items']
 payload={'rates':[{'project_type':'text_annotation','direction':'text_annotation','source_language_id':str(a.id),'currency':'CNY','unit':'条','amount':'1','quantity':2},{'project_type':'text_annotation','direction':'text_annotation','source_language_id':str(b.id),'currency':'CNY','unit':'条','amount':'1','quantity':3}]}
 applied=references.apply('annotation',payload,library)
 assert Decimal(str(applied['rates'][0]['amount']))==15
 assert Decimal(str(applied['rates'][1]['amount']))==20
 assert [row['quantity'] for row in applied['rates']]==[2,3]
 rates.delete_rate(client.id,UUID(first['id']),2,db,user)
 assert len(rates.read_rates(client.id,db,user)['items'])==1


def test_project_initial_prices_and_finance_keep_language_binding(environment):
 db,user,client,project,a,b=setup_scope(environment)
 project.price_items[0].project_type='text_annotation';project.price_items[0].source_language_id=a.id
 db.commit()
 value=finance.context(db,'annotation',project)
 assert value['payload']['rates'][0]['source_language_id']==str(a.id)
 assert len(value['pricing_scope_choices'])==2
 assert {item['source_language_id'] for item in value['pricing_scope_choices']}=={str(a.id),str(b.id)}


def test_finance_save_and_customer_reference_update_preserve_language_quantities(environment,monkeypatch):
 db,user,client,project,a,b=setup_scope(environment)
 monkeypatch.setattr('permission_service.user_has_permission',lambda *_:True)
 current=finance.read('annotation',project.id,db,user)
 payload=current['payload']
 payload['rates']=[dict(project_type='text_annotation',direction='text_annotation',source_language_id=str(language.id),target_language_id=None,currency='CNY',unit='条',quantity=quantity,amount=amount,tax_prices={'unit_price_excl_tax':amount}) for language,quantity,amount in [(a,2,10),(b,3,20)]]
 payload['settlement']['tax_basis']='excl_tax'
 payload['aggregate_version']=current['aggregate_version']
 saved=finance.put('annotation',project.id,finance.Write.model_validate(payload),db,user)
 refs=rates.read_rates(client.id,db,user)['items']
 assert len(refs)==2
 first=next(row for row in refs if row['source_language_id']==str(a.id))
 rates.update_rate(client.id,UUID(first['id']),rates.RateUpdate(project_type='text_annotation',source_language_id=a.id,currency='CNY',unit='item',amount=15,tax_prices={'unit_price_excl_tax':15},revision=first['revision']),db,user)
 final=finance.read('annotation',project.id,db,user)['payload']['rates']
 assert [Decimal(str(row['amount'])) for row in final]==[15,20]
 assert [Decimal(str(row['quantity'])) for row in final]==[2,3]
 assert project.price_items[0].amount==Decimal('0.125')
