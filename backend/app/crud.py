"""Fabrique de routes CRUD : droits par action, contrôle de saisie (Pydantic), anti-doublons,
journalisation de chaque opération (CPS exigences 9, 10, 14)."""
from datetime import date, datetime
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import audit, require
from .database import get_db
from .models import Utilisateur


def to_dict(obj) -> dict:
    out = {}
    for col in obj.__table__.columns:
        v = getattr(obj, col.name)
        out[col.name] = v.isoformat() if isinstance(v, (date, datetime)) else v
    return out


def proc_label(p) -> dict:
    return {"processus_code": p.code, "processus_nom": p.nom} if p else {"processus_code": None, "processus_nom": None}


def commit_ou_doublon(db: Session):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Doublon : un enregistrement identique existe déjà")


def jsonable(d: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, (date, datetime)) else v) for k, v in d.items()}


def crud(router: APIRouter, path: str, model, module: str, create_schema: type[BaseModel], update_schema: type[BaseModel],
         serialize: Callable = to_dict, order_by=None, journaliser_consultation: bool = False,
         avant_creation: Callable | None = None):
    nom = model.__tablename__

    @router.get(path, name=f"liste_{nom}")
    def lister(db: Session = Depends(get_db), _: Utilisateur = Depends(require(module, "CONSULTER"))):
        q = db.query(model)
        if order_by is not None:
            q = q.order_by(*order_by) if isinstance(order_by, tuple) else q.order_by(order_by)
        return [serialize(o) for o in q.all()]

    @router.get(path + "/{oid}", name=f"detail_{nom}")
    def detail(oid: int, request: Request, db: Session = Depends(get_db),
               user: Utilisateur = Depends(require(module, "CONSULTER"))):
        o = db.get(model, oid)
        if not o:
            raise HTTPException(404, "Introuvable")
        if journaliser_consultation:
            audit(db, user.email, "CONSULTATION", f"{nom}:{oid}", request=request)
        return serialize(o)

    @router.post(path, status_code=201, name=f"creer_{nom}")
    def creer(body: create_schema, request: Request, db: Session = Depends(get_db),  # type: ignore[valid-type]
              user: Utilisateur = Depends(require(module, "CREER"))):
        data = body.model_dump()
        if avant_creation:
            data = avant_creation(db, data)
        o = model(**data)
        db.add(o)
        commit_ou_doublon(db)
        audit(db, user.email, "CREATION", f"{nom}:{o.id}", jsonable(data), request)
        return serialize(o)

    @router.patch(path + "/{oid}", name=f"modifier_{nom}")
    def modifier(oid: int, body: update_schema, request: Request, db: Session = Depends(get_db),  # type: ignore[valid-type]
                 user: Utilisateur = Depends(require(module, "MODIFIER"))):
        o = db.get(model, oid)
        if not o:
            raise HTTPException(404, "Introuvable")
        changes = body.model_dump(exclude_none=True)
        avant = {k: getattr(o, k) for k in changes}
        for k, v in changes.items():
            setattr(o, k, v)
        commit_ou_doublon(db)
        audit(db, user.email, "MODIFICATION", f"{nom}:{oid}", {"avant": jsonable(avant), "apres": jsonable(changes)}, request)
        return serialize(o)

    @router.delete(path + "/{oid}", status_code=204, name=f"supprimer_{nom}")
    def supprimer(oid: int, request: Request, db: Session = Depends(get_db),
                  user: Utilisateur = Depends(require(module, "SUPPRIMER"))):
        o = db.get(model, oid)
        if not o:
            raise HTTPException(404, "Introuvable")
        snapshot = jsonable(to_dict(o))
        db.delete(o)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Suppression impossible : l'objet est référencé ailleurs")
        audit(db, user.email, "SUPPRESSION", f"{nom}:{oid}", snapshot, request)
